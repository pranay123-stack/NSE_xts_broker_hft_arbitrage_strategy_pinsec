"""Handler - Single responsibility: Main loop coordination."""

import time
from typing import Optional, Dict
from src.shared.redis import HFTClient
from src.shared.error_management import log_exception, RedisConnectionException
from src.shared.system_halt_listener import SystemHaltListener, create_halt_handler
from .config import StrategyConfig
from .price_state import PriceState
from .tick_consumer import TickConsumer
from .signal_publisher import SignalPublisher
from .entry_checker import EntryChecker
from .exit_checker import ExitChecker
from .subscription_manager import SubscriptionManager, round_to_strike

# Optional TimescaleDB (graceful degradation if unavailable)
try:
    from src.shared.database import TradingDataManager
    TIMESCALE_AVAILABLE = True
except ImportError:
    TradingDataManager = None
    TIMESCALE_AVAILABLE = False


class StrategyHandler:
    """Main handler - coordinates all components."""

    def __init__(self, logger=None):
        self.logger = logger
        self.running = False

        # Components
        self.client: Optional[HFTClient] = None
        self.price_state: Optional[PriceState] = None
        self.tick_consumer: Optional[TickConsumer] = None
        self.signal_publisher: Optional[SignalPublisher] = None
        self.entry_checker: Optional[EntryChecker] = None
        self.exit_checker: Optional[ExitChecker] = None
        self.subscription_manager: Optional[SubscriptionManager] = None

        # System halt listener (for critical process crashes)
        self.halt_listener: Optional[SystemHaltListener] = None

        # TimescaleDB persistence (optional - graceful degradation)
        self.db_manager: Optional['TradingDataManager'] = None
        self.db_available = False

        # State
        self.active_positions: Dict[str, dict] = {}
        self.ticks_processed = 0
        self.last_logged_ltp: Dict[int, float] = {}  # For smart logging

        # ATM tracking for dynamic subscriptions
        self.current_atm: Optional[int] = None
        self.waiting_for_options = False

        # Option instrument IDs (fetched from Redis)
        self.current_call_id: Optional[int] = None
        self.current_put_id: Optional[int] = None
        self.option_strike: Optional[int] = None

    def start(self) -> None:
        """Start strategy handler."""
        if self.logger:
            self.logger.info("=" * 60)
            self.logger.info("STARTING STRATEGY")
            self.logger.info("=" * 60)

        # Initialize Redis client
        self.client = HFTClient(
            host=StrategyConfig.REDIS_HOST,
            port=StrategyConfig.REDIS_PORT,
            process_name="strategy",
            logger=self.logger
        )

        # Initialize TimescaleDB (optional - graceful degradation)
        self._init_database()

        # Crash recovery - try DB first (handles Redis crash), then Redis
        self._recover_from_db()  # Recovery from TimescaleDB (if Redis crashed)

        # Check for Redis crash (client startup_recovery only works if Redis was running)
        recovery = self.client.startup_recovery()
        if recovery.get("crash_detected"):
            if self.logger:
                self.logger.warning("Process crash detected - recovering positions from Redis")
            self._load_positions()

        # Initialize components
        self.price_state = PriceState()
        self.tick_consumer = TickConsumer(self.client, self.logger)
        self.signal_publisher = SignalPublisher(self.client, self.logger)
        self.entry_checker = EntryChecker(self.price_state, self.logger)
        self.exit_checker = ExitChecker(self.price_state, self.logger)
        self.subscription_manager = SubscriptionManager(self.client, self.logger)

        # Initialize system halt listener (critical process crash handler)
        self._init_halt_listener()

        # Create consumer groups
        self.client.create_consumer_group(
            StrategyConfig.STREAM_TICKS,
            StrategyConfig.CONSUMER_GROUP
        )
        self.client.create_consumer_group(
            StrategyConfig.STREAM_STRATEGY_UPDATES,
            StrategyConfig.CONSUMER_GROUP
        )

        # Publish subscriptions
        self._publish_subscriptions()

        # Start main loop
        self.running = True
        self._run()

    def stop(self) -> None:
        """Stop strategy handler."""
        if self.logger:
            self.logger.info("Stopping Strategy...")

        self.running = False

        if self.client:
            self.client.graceful_shutdown()

        if self.logger:
            self.logger.info("Strategy stopped")

    def _run(self) -> None:
        """Main loop - consume ticks, generate signals."""
        try:
            for tick in self.tick_consumer.consume():
                if not self.running:
                    break

                # Update price state (use current time for staleness check)
                current_time_ms = int(time.time() * 1000)
                self.price_state.update(
                    tick.instrument_id,
                    tick.ltp,
                    tick.bid,
                    tick.ask,
                    current_time_ms  # Use current time, not tick's exchange timestamp
                )

                self.ticks_processed += 1

                # Check if this is futures tick - calculate ATM
                if tick.instrument_id == StrategyConfig.FUTURES_ID:
                    self._handle_futures_tick(tick)

                # Log tick (smart logging - only on price change >= 1 point)
                last_ltp = self.last_logged_ltp.get(tick.instrument_id, 0)
                if last_ltp == 0 or abs(tick.ltp - last_ltp) >= 1.0:
                    self.last_logged_ltp[tick.instrument_id] = tick.ltp
                    if self.logger:
                        self.logger.info(
                            f"[RECV <- xts:ticks] [ID: {tick.instrument_id} | LTP: {tick.ltp:.2f}]"
                        )

                    # Log strategy processing status
                    self._log_strategy_status(tick)

                # Check exits for active positions
                for position in self.active_positions.values():
                    exit_signal = self.exit_checker.check(position)
                    if exit_signal:
                        self.signal_publisher.publish(exit_signal)
                        self._persist_signal(exit_signal)  # Persist exit signal

                # Check for arbitrage entry if we have ATM and all prices
                if self.current_atm:
                    self._check_arbitrage_entry()

                # Heartbeat every 1000 ticks
                if self.ticks_processed % 1000 == 0:
                    self.client.update_heartbeat()
                    if self.logger:
                        self.logger.info(f"[STATS] Processed {self.ticks_processed} ticks | ATM={self.current_atm} | Positions={len(self.active_positions)}")

        except KeyboardInterrupt:
            self.stop()

        except RedisConnectionException as e:
            log_exception(e, self.logger, component="Strategy", message="Redis connection lost")
            self.stop()

        except Exception as e:
            log_exception(e, self.logger, component="Strategy", message="Fatal error")
            self.stop()

    def _load_positions(self) -> None:
        """Load active positions from Redis."""
        try:
            positions = self.client.get_all_positions()
            for pos_id, pos_data in positions.items():
                if pos_data.get("status") == "OPEN":
                    self.active_positions[pos_id] = pos_data

            if self.logger:
                self.logger.info(f"Loaded {len(self.active_positions)} positions")

        except Exception as e:
            if self.logger:
                self.logger.error(f"Failed to load positions: {e}")

    def _log_strategy_status(self, tick) -> None:
        """Log strategy processing status for the tick."""
        if not self.logger:
            return

        # Get price state for instrument
        price_data = self.price_state.get(tick.instrument_id)
        if not price_data:
            return

        # Log processing info
        spread = tick.ask - tick.bid if tick.ask > 0 and tick.bid > 0 else 0
        self.logger.info(
            f"[STRATEGY] Processing ID={tick.instrument_id} | "
            f"Bid={tick.bid:.2f} Ask={tick.ask:.2f} Spread={spread:.2f} | "
            f"Positions={len(self.active_positions)} | "
            f"Entry threshold={StrategyConfig.ENTRY_THRESHOLD}"
        )

    def _handle_futures_tick(self, tick) -> None:
        """Handle futures tick - calculate ATM and send subscription if needed."""
        # Calculate ATM from futures price
        new_atm = round_to_strike(tick.ltp, StrategyConfig.STRIKE_STEP)

        # Check if ATM changed
        if self.current_atm != new_atm:
            old_atm = self.current_atm
            self.current_atm = new_atm

            # Send subscription request for new ATM strike options
            self.subscription_manager.send_subscription_request(
                strike=new_atm,
                expiry=StrategyConfig.EXPIRY
            )

            if self.logger:
                if old_atm is None:
                    self.logger.info(
                        f"[ATM] Initial ATM={new_atm} (Futures={tick.ltp:.2f}) | "
                        f"Subscribing to {new_atm} CE/PE"
                    )
                else:
                    self.logger.info(
                        f"[ATM UPDATE] {old_atm} -> {new_atm} (Futures={tick.ltp:.2f}) | "
                        f"Subscribing to {new_atm} CE/PE"
                    )

            self.waiting_for_options = True

    def _check_arbitrage_entry(self) -> None:
        """Check for arbitrage entry opportunity using Put-Call Parity."""
        # Fetch option IDs from Redis if not already loaded or if ATM changed
        if self.waiting_for_options or not self.current_call_id or not self.current_put_id:
            self._fetch_option_ids()

        # Need all three instrument IDs
        if not all([self.current_call_id, self.current_put_id, self.option_strike]):
            return

        # Use entry checker to evaluate arbitrage opportunity
        signal = self.entry_checker.check(
            call_id=self.current_call_id,
            put_id=self.current_put_id,
            future_id=StrategyConfig.FUTURES_ID,
            strike=float(self.option_strike),
            active_positions=self.active_positions
        )

        if signal:
            self.signal_publisher.publish(signal)

            # Persist signal with market snapshot to TimescaleDB
            market_snapshot = {
                'strike': self.option_strike,
                'call_ltp': self.price_state.get_ltp(self.current_call_id),
                'put_ltp': self.price_state.get_ltp(self.current_put_id),
                'fut_ltp': self.price_state.get_ltp(StrategyConfig.FUTURES_ID),
                'spread': getattr(signal, 'spread', None),
            }
            self._persist_signal(signal, market_snapshot)

            if self.logger:
                self.logger.info(f"[SIGNAL PUBLISHED] Entry signal sent to OMS")

    def _fetch_option_ids(self) -> None:
        """Fetch current option instrument IDs from Redis (published by Market Data)."""
        try:
            option_data = self.client.redis.hgetall("xts:options:current")
            if option_data:
                new_call_id = int(option_data.get(b"call_id", option_data.get("call_id", 0)))
                new_put_id = int(option_data.get(b"put_id", option_data.get("put_id", 0)))
                new_strike = int(option_data.get(b"strike", option_data.get("strike", 0)))

                if new_call_id and new_put_id and new_strike:
                    # Check if IDs changed
                    if (self.current_call_id != new_call_id or
                        self.current_put_id != new_put_id or
                        self.option_strike != new_strike):

                        self.current_call_id = new_call_id
                        self.current_put_id = new_put_id
                        self.option_strike = new_strike
                        self.waiting_for_options = False

                        if self.logger:
                            self.logger.info(
                                f"[OPTIONS] Loaded IDs from Redis: "
                                f"CE={new_call_id}, PE={new_put_id}, Strike={new_strike}"
                            )
        except Exception as e:
            if self.logger:
                self.logger.error(f"Failed to fetch option IDs: {e}")

    def _publish_subscriptions(self) -> None:
        """Publish initial subscription requests to Market Data."""
        if self.logger:
            self.logger.info(
                f"Strategy waiting for futures data (ID={StrategyConfig.FUTURES_ID}) "
                f"to calculate ATM and subscribe to options"
            )

    def _init_database(self) -> None:
        """Initialize TimescaleDB connection with graceful degradation.

        If database is unavailable, system continues with Redis-only persistence.
        """
        if not TIMESCALE_AVAILABLE:
            if self.logger:
                self.logger.warning("[DB] TimescaleDB module not available - signals will not be persisted to DB")
            return

        try:
            self.db_manager = TradingDataManager.from_config(self.logger)

            # Test connection
            if self.db_manager.is_available():
                self.db_available = True
                if self.logger:
                    self.logger.info("[DB] TimescaleDB connected - signals will be persisted")
            else:
                self.db_available = False
                if self.logger:
                    self.logger.warning("[DB] TimescaleDB unavailable - graceful degradation (Redis-only mode)")

        except Exception as e:
            self.db_available = False
            if self.logger:
                self.logger.warning(f"[DB] TimescaleDB init failed: {e} - continuing without DB persistence")

    def _recover_from_db(self) -> None:
        """Recover pending signals from TimescaleDB on startup.

        This handles Redis crash scenario where Redis lost all state.
        We check for PENDING signals that need to be re-published to OMS.
        """
        if not self.db_available or not self.db_manager:
            if self.logger:
                self.logger.info("[DB] DB recovery skipped - not available")
            return

        try:
            # Get pending signals from today
            pending_signals = self.db_manager.get_daily_signals()
            if not pending_signals:
                if self.logger:
                    self.logger.info("[DB] No pending signals to recover from DB")
                return

            # Filter for PENDING signals that haven't been processed
            pending_count = 0
            for signal in pending_signals:
                if signal.status == 'PENDING':
                    pending_count += 1
                    # Log warning - signals stuck in PENDING state
                    if self.logger:
                        self.logger.warning(
                            f"[DB RECOVERY] Found pending signal: {signal.signal_id} "
                            f"({signal.signal_type} {signal.strategy})"
                        )

            if pending_count > 0:
                if self.logger:
                    self.logger.warning(
                        f"[DB RECOVERY] {pending_count} pending signals found - "
                        f"these may need manual review (OMS should process if still pending)"
                    )
            else:
                if self.logger:
                    self.logger.info("[DB] No pending signals need recovery")

        except Exception as e:
            if self.logger:
                self.logger.warning(f"[DB] Recovery check failed: {e}")

    def _persist_signal(self, signal, market_snapshot: dict = None) -> None:
        """Persist signal to TimescaleDB (non-blocking, graceful degradation).

        Args:
            signal: Signal object to persist
            market_snapshot: Optional dict with call_ltp, put_ltp, fut_ltp, spread
        """
        if not self.db_available or not self.db_manager:
            return

        try:
            signal_data = {
                'signal_id': signal.signal_id,
                'signal_type': signal.signal_type.value.upper(),
                'strategy': signal.strategy_id,
                'instrument_id': signal.instrument_id,
                'side': signal.side.value,
                'quantity': signal.quantity,
                'price': signal.price,
                'status': 'PENDING',
                'decision': 'ENTER' if signal.signal_type.value == 'entry' else 'EXIT',
            }

            # Add market snapshot if provided
            if market_snapshot:
                signal_data.update({
                    'strike': market_snapshot.get('strike'),
                    'call_ltp': market_snapshot.get('call_ltp'),
                    'put_ltp': market_snapshot.get('put_ltp'),
                    'fut_ltp': market_snapshot.get('fut_ltp'),
                    'spread': market_snapshot.get('spread'),
                })

            self.db_manager.save_signal(signal_data)

        except Exception as e:
            # Non-blocking - log and continue
            if self.logger:
                self.logger.warning(f"[DB] Signal persist failed: {e}")

    def _init_halt_listener(self) -> None:
        """Initialize system halt listener for critical process crashes.

        When OMS/Execution/RMS crashes, this listener receives notification
        and triggers graceful shutdown with state persistence.
        """
        try:
            # Create halt handler with state save callback
            halt_handler = create_halt_handler(
                process_name="Strategy",
                save_state_fn=self._save_state_on_halt,
                cleanup_fn=self.stop,
                logger=self.logger
            )

            # Initialize listener
            self.halt_listener = SystemHaltListener(
                redis_client=self.client.redis,
                on_halt_callback=halt_handler,
                process_name="strategy",
                logger=self.logger
            )

            # Check if system is already halted (kill switch active)
            if self.halt_listener.check_kill_switch():
                kill_info = self.halt_listener.get_kill_switch_info()
                if self.logger:
                    self.logger.critical(
                        f"[STRATEGY] KILL SWITCH ACTIVE - Cannot start trading. "
                        f"Reason: {kill_info.get('reason', 'unknown')}"
                    )
                raise RuntimeError("Kill switch active - trading halted")

            # Start listening for halt signals
            self.halt_listener.start()

            if self.logger:
                self.logger.info("[STRATEGY] System halt listener initialized")

        except RuntimeError:
            raise
        except Exception as e:
            if self.logger:
                self.logger.warning(f"[STRATEGY] Halt listener init failed: {e} - continuing without")

    def _save_state_on_halt(self) -> None:
        """Save strategy state before emergency shutdown.

        Called by halt listener when critical process crashes.
        Persists active positions and pending signals to DB.
        """
        if self.logger:
            self.logger.critical("[STRATEGY] Saving state before emergency shutdown...")

        try:
            # Save active positions to Redis (for quick recovery)
            if self.client and self.active_positions:
                for pos_id, position in self.active_positions.items():
                    try:
                        self.client.redis.hset(
                            f"strategy:emergency_state:{pos_id}",
                            mapping={
                                "position_id": pos_id,
                                "status": position.get("status", "UNKNOWN"),
                                "instrument_id": str(position.get("instrument_id", "")),
                                "side": position.get("side", ""),
                                "quantity": str(position.get("quantity", 0)),
                                "entry_price": str(position.get("entry_price", 0)),
                                "halt_time": time.strftime("%Y-%m-%dT%H:%M:%S"),
                            }
                        )
                    except Exception as e:
                        if self.logger:
                            self.logger.error(f"Failed to save position {pos_id}: {e}")

                # Set expiry for emergency state keys (1 hour)
                for pos_id in self.active_positions:
                    try:
                        self.client.redis.expire(f"strategy:emergency_state:{pos_id}", 3600)
                    except Exception:
                        pass

            # Save price state snapshot
            if self.price_state and self.client:
                try:
                    price_snapshot = {
                        "atm": str(self.current_atm or ""),
                        "call_id": str(self.current_call_id or ""),
                        "put_id": str(self.current_put_id or ""),
                        "ticks_processed": str(self.ticks_processed),
                        "halt_time": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    }
                    self.client.redis.hset("strategy:emergency_state:snapshot", mapping=price_snapshot)
                    self.client.redis.expire("strategy:emergency_state:snapshot", 3600)
                except Exception as e:
                    if self.logger:
                        self.logger.error(f"Failed to save price snapshot: {e}")

            if self.logger:
                self.logger.critical(
                    f"[STRATEGY] State saved: {len(self.active_positions)} positions, "
                    f"{self.ticks_processed} ticks processed"
                )

        except Exception as e:
            if self.logger:
                self.logger.error(f"[STRATEGY] Failed to save state on halt: {e}")
