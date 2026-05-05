"""Handler - Single responsibility: Main loop coordination."""

import threading
from typing import Optional, List
from src.shared.redis import HFTClient
from src.shared.error_management import log_exception, RedisConnectionException
from .config import RMSConfig
from .risk_result import RiskResult
from .request_consumer import RequestConsumer
from .response_publisher import ResponsePublisher
from .position_limit_check import PositionLimitCheck
from .loss_limit_check import LossLimitCheck
from .order_size_check import OrderSizeCheck
from .db_persister import DBPersister
from .multileg_risk_check import MultilegRiskCheck
from .multileg_request_consumer import MultilegRequestConsumer
from .multileg_response_publisher import MultilegResponsePublisher


class RMSHandler:
    """Main handler - coordinates all components."""

    def __init__(self, logger=None):
        self.logger = logger
        self.running = False

        # Components - Single leg
        self.client: Optional[HFTClient] = None
        self.request_consumer: Optional[RequestConsumer] = None
        self.response_publisher: Optional[ResponsePublisher] = None
        self.position_check: Optional[PositionLimitCheck] = None
        self.loss_check: Optional[LossLimitCheck] = None
        self.size_check: Optional[OrderSizeCheck] = None
        self.db_persister: Optional[DBPersister] = None

        # Components - Multi-leg
        self.multileg_check: Optional[MultilegRiskCheck] = None
        self.multileg_consumer: Optional[MultilegRequestConsumer] = None
        self.multileg_publisher: Optional[MultilegResponsePublisher] = None

    def start(self) -> None:
        """Start RMS handler."""
        if self.logger:
            self.logger.info("=" * 60)
            self.logger.info("STARTING RMS")
            self.logger.info("=" * 60)

        # Initialize Redis client
        self.client = HFTClient(
            host=RMSConfig.REDIS_HOST,
            port=RMSConfig.REDIS_PORT,
            process_name="rms",
            logger=self.logger
        )

        # Initialize DB persister first for recovery
        self.db_persister = DBPersister(self.logger)

        # Initialize components - Single leg
        self.request_consumer = RequestConsumer(self.client, self.logger)
        self.response_publisher = ResponsePublisher(self.client, self.logger)
        self.position_check = PositionLimitCheck(self.logger)
        self.loss_check = LossLimitCheck(self.logger)
        self.size_check = OrderSizeCheck(self.logger)

        # Initialize components - Multi-leg
        self.multileg_check = MultilegRiskCheck(self.logger)
        self.multileg_consumer = MultilegRequestConsumer(self.client, self.logger)
        self.multileg_publisher = MultilegResponsePublisher(self.client, self.logger)

        # Recovery: Always load state from DB on startup
        # This handles both process crash AND Redis crash scenarios
        self._recover_from_db()

        # Check for process crash (Redis still had our state)
        recovery = self.client.startup_recovery()
        if recovery.get("crash_detected"):
            if self.logger:
                self.logger.warning("Process crash detected - state already recovered from DB")

        # Create consumer group
        self.client.create_consumer_group(
            RMSConfig.STREAM_RISK_REQUESTS,
            RMSConfig.CONSUMER_GROUP
        )

        # Start main loop and multi-leg consumer
        self.running = True
        self._start_consumers()

    def stop(self) -> None:
        """Stop RMS handler."""
        if self.logger:
            self.logger.info("Stopping RMS...")

        self.running = False

        # Save current P&L state before shutdown
        if self.db_persister and self.loss_check:
            daily_pnl = self.loss_check.get_daily_pnl()
            realized_pnl = self.loss_check.get_realized_pnl()
            self.db_persister.save_daily_pnl(daily_pnl, realized_pnl)

        if self.client:
            self.client.graceful_shutdown()

        if self.logger:
            self.logger.info("RMS stopped")

    def _start_consumers(self) -> None:
        """Start all consumer threads."""
        # Single-leg consumer thread
        single_thread = threading.Thread(target=self._run, daemon=True)

        # Multi-leg consumer thread
        multileg_thread = threading.Thread(target=self._run_multileg, daemon=True)

        single_thread.start()
        multileg_thread.start()

        # Wait for threads
        try:
            while self.running:
                single_thread.join(timeout=1)
                multileg_thread.join(timeout=1)
        except KeyboardInterrupt:
            self.stop()

    def _run(self) -> None:
        """Main loop - consume requests, run checks, publish responses."""
        try:
            for order in self.request_consumer.consume():
                if not self.running:
                    break

                # Run all risk checks
                result = self._check_all(order)

                # Publish response
                self.response_publisher.publish(result)

                # Heartbeat
                self.client.update_heartbeat()

        except KeyboardInterrupt:
            self.stop()

        except RedisConnectionException as e:
            log_exception(e, self.logger, component="RMS", message="Redis connection lost")
            self.stop()

        except Exception as e:
            log_exception(e, self.logger, component="RMS", message="Fatal error")
            self.stop()

    def _check_all(self, order: dict) -> RiskResult:
        """Run all risk checks on order."""
        order_id = order.get("order_id")

        # Check 1: Order size
        result = self.size_check.check(order)
        if not result.approved:
            self._save_breach(result)
            return result

        # Check 2: Position limit
        result = self.position_check.check(order)
        if not result.approved:
            self._save_breach(result)
            return result

        # Check 3: Daily loss
        result = self.loss_check.check(order)
        if not result.approved:
            self._save_breach(result)
            return result

        # All checks passed
        return RiskResult.approve(order_id)

    def _save_breach(self, result: RiskResult) -> None:
        """Save risk breach to database."""
        if self.db_persister:
            self.db_persister.save_risk_breach(
                order_id=result.order_id,
                check_name=result.check_name,
                reason=result.reason,
                limit_value=result.limit_value,
                actual_value=result.actual_value
            )

    def _recover_from_db(self) -> None:
        """Recover state from TimescaleDB on startup.

        This handles:
        1. New trading day - reset daily P&L, carry forward positions
        2. Same day crash recovery - reload P&L and positions
        3. Redis crash - same as above
        """
        try:
            # Check if this is a new trading day
            is_new_day, last_trade_date = self.db_persister.is_new_trading_day()

            if is_new_day:
                self._handle_new_trading_day(last_trade_date)
            else:
                self._handle_same_day_recovery()

            # Always load position totals (carry forward)
            positions = self.db_persister.load_position_totals()
            if positions:
                self.position_check.set_positions(positions)
                if self.logger:
                    self.logger.info(f"Loaded {len(positions)} positions from DB")

        except Exception as e:
            if self.logger:
                self.logger.error(f"Failed to recover from DB: {e}")

    def _handle_new_trading_day(self, last_trade_date) -> None:
        """Handle start of new trading day.

        - Reset daily P&L to 0
        - Positions carry forward (handled separately)
        """
        if self.logger:
            self.logger.info("=" * 40)
            self.logger.info("NEW TRADING DAY DETECTED")
            if last_trade_date:
                self.logger.info(f"Last trade date: {last_trade_date}")
            self.logger.info("Resetting daily P&L to 0")
            self.logger.info("=" * 40)

        # Reset daily P&L (positions carry forward but daily P&L resets)
        self.loss_check.set_pnl(0.0, 0.0)

        # Save initial state for today
        self.db_persister.save_daily_pnl(0.0, 0.0)

    def _handle_same_day_recovery(self) -> None:
        """Handle same-day crash recovery.

        - Reload P&L from where we left off
        """
        if self.logger:
            self.logger.info("Same trading day - recovering state")

        # Load today's P&L
        pnl_data = self.db_persister.load_daily_pnl()
        if pnl_data:
            self.loss_check.set_pnl(
                pnl_data.get("daily_pnl", 0.0),
                pnl_data.get("realized_pnl", 0.0)
            )
            if self.logger:
                self.logger.info(f"Recovered P&L from DB: {pnl_data}")

    # ============================================================
    # MULTI-LEG CONSUMER
    # ============================================================

    def _run_multileg(self) -> None:
        """Multi-leg loop - consume multileg requests, run aggregate checks."""
        try:
            for request in self.multileg_consumer.consume():
                if not self.running:
                    break

                # Run aggregate risk checks
                result = self.multileg_check.check(request)

                # Publish response
                self.multileg_publisher.publish(result)

                # Log
                if self.logger:
                    status = "APPROVED" if result.approved else "REJECTED"
                    self.logger.info(
                        f"Multileg {request.get('multileg_id')} risk check: {status}"
                    )

                # Heartbeat
                self.client.update_heartbeat()

        except KeyboardInterrupt:
            pass  # Will be caught by main thread

        except RedisConnectionException as e:
            log_exception(e, self.logger, component="RMS", message="Multileg Redis connection lost")

        except Exception as e:
            log_exception(e, self.logger, component="RMS", message="Multileg fatal error")
