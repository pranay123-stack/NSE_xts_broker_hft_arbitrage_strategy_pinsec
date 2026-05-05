"""Handler - Single responsibility: Main loop coordination."""

import time
from typing import Optional
from src.shared.redis import HFTClient
from src.shared.error_management import log_exception, RedisConnectionException
from .config import PositionManagerConfig
from .update_consumer import UpdateConsumer
from .position_aggregator import PositionAggregator
from .pnl_calculator import PnLCalculator
from .db_persister import DBPersister


class PositionManagerHandler:
    """Main handler - coordinates all components."""

    def __init__(self, logger=None):
        self.logger = logger
        self.running = False

        # Components
        self.client: Optional[HFTClient] = None
        self.update_consumer: Optional[UpdateConsumer] = None
        self.position_aggregator: Optional[PositionAggregator] = None
        self.pnl_calculator: Optional[PnLCalculator] = None
        self.db_persister: Optional[DBPersister] = None

        # Stats
        self.updates_processed = 0
        self.last_persist_time = 0

    def start(self) -> None:
        """Start position manager handler."""
        if self.logger:
            self.logger.info("=" * 60)
            self.logger.info("STARTING POSITION MANAGER")
            self.logger.info("=" * 60)

        # Initialize Redis client
        self.client = HFTClient(
            host=PositionManagerConfig.REDIS_HOST,
            port=PositionManagerConfig.REDIS_PORT,
            process_name="position_manager",
            logger=self.logger
        )

        # Initialize components
        self.update_consumer = UpdateConsumer(self.client, self.logger)
        self.position_aggregator = PositionAggregator(self.logger)
        self.pnl_calculator = PnLCalculator(self.logger)
        self.db_persister = DBPersister(self.logger)

        # Recovery: Handle new day vs same day crash
        self._recover_from_db()

        # Check for process crash (Redis still had our state)
        recovery = self.client.startup_recovery()
        if recovery.get("crash_detected"):
            if self.logger:
                self.logger.warning("Process crash detected - state already recovered from DB")

        # Create consumer group
        self.client.create_consumer_group(
            PositionManagerConfig.STREAM_POSITION_UPDATES,
            PositionManagerConfig.CONSUMER_GROUP
        )

        # Start main loop
        self.running = True
        self.last_persist_time = time.time()
        self._run()

    def stop(self) -> None:
        """Stop position manager handler."""
        if self.logger:
            self.logger.info("Stopping Position Manager...")

        self.running = False

        # Final persist
        self._persist_positions()

        if self.client:
            self.client.graceful_shutdown()

        if self.logger:
            self.logger.info("Position Manager stopped")

    def _run(self) -> None:
        """Main loop - consume updates, aggregate, persist."""
        try:
            for update in self.update_consumer.consume():
                if not self.running:
                    break

                # Process fill
                status = update.get("status")
                if status == "FILLED":
                    position = self.position_aggregator.process_fill(update)

                    # Save to Redis for quick access
                    self.client.save_position(position.position_id, position.to_dict())

                    self.updates_processed += 1

                # Periodic persist to DB
                if time.time() - self.last_persist_time > PositionManagerConfig.PERSIST_INTERVAL:
                    self._persist_positions()
                    self.last_persist_time = time.time()

                # Heartbeat
                self.client.update_heartbeat()

                # Log stats periodically
                if self.updates_processed % 100 == 0:
                    pnl = self.pnl_calculator.calculate_total(
                        self.position_aggregator.get_all_open()
                    )
                    if self.logger:
                        self.logger.info(
                            f"Processed: {self.updates_processed} | "
                            f"Total P&L: {pnl['total_pnl']:.2f}"
                        )

        except KeyboardInterrupt:
            self.stop()

        except RedisConnectionException as e:
            log_exception(e, self.logger, component="PositionManager", message="Redis connection lost")
            self.stop()

        except Exception as e:
            log_exception(e, self.logger, component="PositionManager", message="Fatal error")
            self.stop()

    def _recover_from_db(self) -> None:
        """Recover state from TimescaleDB on startup.

        This handles:
        1. New trading day - carry forward positions, reset daily P&L
        2. Same day crash recovery - reload positions as-is
        """
        try:
            # Check if this is a new trading day
            is_new_day, last_trade_date = self.db_persister.is_new_trading_day()

            if is_new_day:
                self._handle_new_trading_day(last_trade_date)
            else:
                self._handle_same_day_recovery()

        except Exception as e:
            if self.logger:
                self.logger.error(f"Failed to recover from DB: {e}")

    def _handle_new_trading_day(self, last_trade_date) -> None:
        """Handle start of new trading day.

        - Carry forward open positions
        - Reset unrealized P&L (recalculate from current prices)
        - Keep realized P&L as historical
        """
        if self.logger:
            self.logger.info("=" * 40)
            self.logger.info("NEW TRADING DAY DETECTED")
            if last_trade_date:
                # Log previous day summary
                prev_pnl = self.db_persister.get_previous_day_pnl(last_trade_date)
                self.logger.info(f"Previous day ({last_trade_date}):")
                self.logger.info(f"  Realized P&L: {prev_pnl['realized_pnl']:.2f}")
                self.logger.info(f"  Unrealized P&L: {prev_pnl['unrealized_pnl']:.2f}")
            self.logger.info("=" * 40)

        # Reset unrealized P&L for new day (will recalculate with current prices)
        reset_count = self.db_persister.reset_daily_pnl_for_positions()
        if self.logger:
            self.logger.info(f"Reset unrealized P&L for {reset_count} positions")

        # Load positions (carry forward)
        self._load_positions()

    def _handle_same_day_recovery(self) -> None:
        """Handle same-day crash recovery.

        - Reload positions with their current P&L state
        """
        if self.logger:
            self.logger.info("Same trading day - recovering positions")

        self._load_positions()

    def _load_positions(self) -> None:
        """Load positions from database."""
        try:
            positions = self.db_persister.load_open_positions()
            for pos_id, position in positions.items():
                self.position_aggregator._positions[pos_id] = position
                if position.quantity > 0:
                    self.position_aggregator._by_instrument[position.instrument_id] = pos_id

            if self.logger:
                self.logger.info(f"Loaded {len(positions)} positions from DB")

        except Exception as e:
            if self.logger:
                self.logger.error(f"Failed to load positions: {e}")

    def _persist_positions(self) -> None:
        """Persist all positions to database."""
        try:
            positions = self.position_aggregator.get_all()
            saved = self.db_persister.save_batch(positions)

            if self.logger:
                self.logger.debug(f"Persisted {saved} positions to DB")

        except Exception as e:
            if self.logger:
                self.logger.error(f"Failed to persist positions: {e}")

    def get_daily_pnl(self) -> float:
        """Get total daily P&L."""
        pnl = self.pnl_calculator.calculate_total(
            self.position_aggregator.get_all()
        )
        return pnl.get("total_pnl", 0.0)
