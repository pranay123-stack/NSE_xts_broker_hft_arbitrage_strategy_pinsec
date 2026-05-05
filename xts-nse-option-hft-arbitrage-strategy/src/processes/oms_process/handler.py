"""Handler - Single responsibility: Main loop coordination."""

import threading
import time
from typing import Optional
import redis
from src.shared.redis import HFTClient
from src.shared.error_management import log_exception, RedisConnectionException
from src.shared.system_halt_listener import SystemHaltListener, KILL_SWITCH_KEY
from .config import OMSConfig
from .order import Order, OrderStatus
from .order_tracker import OrderTracker
from .signal_consumer import SignalConsumer
from .risk_requester import RiskRequester
from .execution_requester import ExecutionRequester
from .position_publisher import PositionPublisher
from .strategy_publisher import StrategyPublisher
from .db_persister import DBPersister
from .price_service import PriceService
from .multileg_order import MultilegOrder, MultilegStatus
from .multileg_tracker import MultilegTracker
from .multileg_risk_requester import MultilegRiskRequester
from .multileg_execution_requester import MultilegExecutionRequester


class OMSHandler:
    """Main handler - coordinates all components."""

    def __init__(self, logger=None):
        self.logger = logger
        self.running = False

        # Components - Single leg
        self.client: Optional[HFTClient] = None
        self.order_tracker: Optional[OrderTracker] = None
        self.signal_consumer: Optional[SignalConsumer] = None
        self.risk_requester: Optional[RiskRequester] = None
        self.execution_requester: Optional[ExecutionRequester] = None
        self.position_publisher: Optional[PositionPublisher] = None
        self.strategy_publisher: Optional[StrategyPublisher] = None
        self.db_persister: Optional[DBPersister] = None
        self.price_service: Optional[PriceService] = None

        # Components - Multi-leg
        self.multileg_tracker: Optional[MultilegTracker] = None
        self.multileg_risk_requester: Optional[MultilegRiskRequester] = None
        self.multileg_exec_requester: Optional[MultilegExecutionRequester] = None

    def start(self) -> None:
        """Start OMS handler."""
        if self.logger:
            self.logger.info("=" * 60)
            self.logger.info("STARTING OMS")
            self.logger.info("=" * 60)

        # Initialize Redis client
        self.client = HFTClient(
            host=OMSConfig.REDIS_HOST,
            port=OMSConfig.REDIS_PORT,
            process_name="oms",
            logger=self.logger
        )

        # Check if system is halted (kill switch active) before starting
        self._check_kill_switch_on_startup()

        # Initialize components
        self.order_tracker = OrderTracker(self.logger)
        self.db_persister = DBPersister(self.logger)

        # Recovery: Always load pending orders from DB on startup
        # This handles both process crash AND Redis crash scenarios
        self._recover_from_db()

        # Check for process crash (Redis still had our state)
        recovery = self.client.startup_recovery()
        if recovery.get("crash_detected"):
            if self.logger:
                self.logger.warning("Process crash detected - state already recovered from DB")

        self.signal_consumer = SignalConsumer(self.client, self.logger)
        self.risk_requester = RiskRequester(self.client, self.logger)
        self.execution_requester = ExecutionRequester(self.client, self.logger)
        self.position_publisher = PositionPublisher(self.client, self.logger)
        self.strategy_publisher = StrategyPublisher(self.client, self.logger)
        self.price_service = PriceService(self.client, self.logger)

        # Initialize multi-leg components
        self.multileg_tracker = MultilegTracker(self.logger)
        self.multileg_risk_requester = MultilegRiskRequester(self.client, self.logger)
        self.multileg_exec_requester = MultilegExecutionRequester(self.client, self.logger)

        # Process any queued re-sends from recovery
        self._process_requeue()

        # Create consumer groups
        self.client.create_consumer_group(OMSConfig.STREAM_SIGNALS, OMSConfig.CONSUMER_GROUP)
        self.client.create_consumer_group(OMSConfig.STREAM_RISK_RESPONSES, OMSConfig.CONSUMER_GROUP)
        self.client.create_consumer_group(OMSConfig.STREAM_EXECUTION_RESPONSES, OMSConfig.CONSUMER_GROUP)

        # Start consumer threads
        self.running = True
        self._start_consumers()

    def stop(self) -> None:
        """Stop OMS handler."""
        if self.logger:
            self.logger.info("Stopping OMS...")

        self.running = False

        # Persist all orders before shutdown
        if self.db_persister and self.order_tracker:
            self.db_persister.save_batch(self.order_tracker.get_all())

        if self.client:
            self.client.graceful_shutdown()

        if self.logger:
            self.logger.info("OMS stopped")

    def _start_consumers(self) -> None:
        """Start all consumer threads."""
        # Start signal consumer in main thread
        signal_thread = threading.Thread(target=self._consume_signals, daemon=True)
        risk_thread = threading.Thread(target=self._consume_risk_responses, daemon=True)
        exec_thread = threading.Thread(target=self._consume_execution_responses, daemon=True)

        # Multi-leg consumer threads
        multileg_risk_thread = threading.Thread(
            target=self._consume_multileg_risk_responses, daemon=True
        )
        multileg_exec_thread = threading.Thread(
            target=self._consume_multileg_execution_responses, daemon=True
        )

        signal_thread.start()
        risk_thread.start()
        exec_thread.start()
        multileg_risk_thread.start()
        multileg_exec_thread.start()

        # Wait for threads
        try:
            while self.running:
                signal_thread.join(timeout=1)
                risk_thread.join(timeout=1)
                exec_thread.join(timeout=1)
                multileg_risk_thread.join(timeout=1)
                multileg_exec_thread.join(timeout=1)
        except KeyboardInterrupt:
            self.stop()

    def _consume_signals(self) -> None:
        """Consume signals from Strategy."""
        while self.running:
            try:
                for signal in self.signal_consumer.consume():
                    if not self.running:
                        break

                    signal_data = signal.to_dict()

                    # Check if this is a multi-leg signal
                    if signal_data.get("type") == "MULTILEG" or "legs" in signal_data:
                        self._handle_multileg_signal(signal_data)
                    else:
                        self._handle_single_leg_signal(signal_data)

                    # Heartbeat
                    self.client.update_heartbeat()

            except redis.exceptions.ResponseError as e:
                if "UNBLOCKED" in str(e) or "no longer exists" in str(e):
                    if self.logger:
                        self.logger.warning(f"Stream was reset, reconnecting...")
                    time.sleep(1)  # Wait before retry
                    continue
                log_exception(e, self.logger, component="OMS", message="Signal consumer error")
                break
            except RedisConnectionException as e:
                log_exception(e, self.logger, component="OMS", message="Signal consumer disconnected")
                break
            except Exception as e:
                log_exception(e, self.logger, component="OMS", message="Signal consumer error")
                break

    def _handle_single_leg_signal(self, signal_data: dict) -> None:
        """Handle single-leg signal (existing behavior)."""
        order = Order.from_signal(signal_data)
        self.order_tracker.add(order)

        if self.logger:
            self.logger.info(f"New order: {order.order_id} from signal {signal_data.get('signal_id')}")

        # Send to RMS
        order = self.order_tracker.update_status(order.order_id, OrderStatus.RISK_PENDING)
        self.risk_requester.send_request(order)

        # Persist to DB
        self.db_persister.save(order)

    def _handle_multileg_signal(self, signal_data: dict) -> None:
        """Handle multi-leg signal (3-leg parallel execution)."""
        # Create multi-leg order from signal
        multileg = MultilegOrder.create(
            signal_id=signal_data.get("signal_id"),
            strategy_id=signal_data.get("strategy_id"),
            legs_config=signal_data.get("legs", []),
            lot_size=signal_data.get("lot_size", OMSConfig.DEFAULT_LOT_SIZE),
        )

        self.multileg_tracker.add(multileg)

        if self.logger:
            self.logger.info(
                f"New multileg order: {multileg.multileg_id} "
                f"({multileg.num_legs} legs, {multileg.total_quantity} total qty)"
            )

        # Update status and send to RMS
        multileg.status = MultilegStatus.RISK_PENDING
        self.multileg_risk_requester.send_request(multileg)

        # Persist multi-leg state to Redis
        self.client.save_multileg_state(multileg.multileg_id, multileg.to_dict())

    def _consume_risk_responses(self) -> None:
        """Consume risk responses from RMS."""
        while self.running:
            try:
                for order_id, approved, reason in self.risk_requester.consume_responses():
                    if not self.running:
                        break

                    if approved:
                        # Send to Execution
                        order = self.order_tracker.update_status(order_id, OrderStatus.RISK_APPROVED)
                        if order:
                            order = self.order_tracker.update_status(order_id, OrderStatus.EXECUTION_PENDING)
                            self.execution_requester.send_request(order)
                            # Persist EXECUTION_PENDING status for crash recovery
                            self.db_persister.save(order)
                            if self.logger:
                                self.logger.info(f"Order approved by RMS: {order_id}")
                    else:
                        # Reject order
                        order = self.order_tracker.update_status(
                            order_id, OrderStatus.RISK_REJECTED, rejection_reason=reason
                        )
                        if order:
                            self.strategy_publisher.publish(order)
                            self.db_persister.save(order)
                            if self.logger:
                                self.logger.warning(f"Order rejected by RMS: {order_id} - {reason}")

            except redis.exceptions.ResponseError as e:
                if "UNBLOCKED" in str(e) or "no longer exists" in str(e):
                    if self.logger:
                        self.logger.warning(f"Risk stream was reset, reconnecting...")
                    time.sleep(1)
                    continue
                log_exception(e, self.logger, component="OMS", message="Risk consumer error")
                break
            except RedisConnectionException as e:
                log_exception(e, self.logger, component="OMS", message="Risk consumer disconnected")
                break
            except Exception as e:
                log_exception(e, self.logger, component="OMS", message="Risk consumer error")
                break

    def _consume_execution_responses(self) -> None:
        """Consume execution responses from Execution."""
        while self.running:
            try:
                for response in self.execution_requester.consume_responses():
                    if not self.running:
                        break

                    order_id = response.get("order_id")
                    status = response.get("status")

                    if status == "FILLED":
                        order = self.order_tracker.update_status(
                            order_id,
                            OrderStatus.FILLED,
                            filled_quantity=response.get("filled_quantity", 0),
                            filled_price=response.get("filled_price", 0),
                            exchange_order_id=response.get("exchange_order_id"),
                        )
                        if order:
                            # Publish to Position Manager AND Strategy
                            self.position_publisher.publish(order)
                            self.strategy_publisher.publish(order)
                            self.db_persister.save(order)
                            if self.logger:
                                self.logger.info(f"Order filled: {order_id}")

                    elif status == "REJECTED":
                        order = self.order_tracker.update_status(
                            order_id,
                            OrderStatus.REJECTED,
                            rejection_reason=response.get("rejection_reason"),
                        )
                        if order:
                            self.strategy_publisher.publish(order)
                            self.db_persister.save(order)
                            if self.logger:
                                self.logger.warning(f"Order rejected: {order_id}")

            except redis.exceptions.ResponseError as e:
                if "UNBLOCKED" in str(e) or "no longer exists" in str(e):
                    if self.logger:
                        self.logger.warning(f"Execution stream was reset, reconnecting...")
                    time.sleep(1)
                    continue
                log_exception(e, self.logger, component="OMS", message="Execution consumer error")
                break
            except RedisConnectionException as e:
                log_exception(e, self.logger, component="OMS", message="Execution consumer disconnected")
                break
            except Exception as e:
                log_exception(e, self.logger, component="OMS", message="Execution consumer error")
                break

    def _recover_from_db(self) -> None:
        """Recover state from TimescaleDB on startup.

        This handles:
        1. Process crash (Redis running) - reload pending orders
        2. Redis crash (fresh Redis) - reload pending orders and re-queue
        """
        try:
            # Load all pending orders from DB
            pending_orders = self.db_persister.load_pending_orders()

            if not pending_orders:
                if self.logger:
                    self.logger.info("No pending orders to recover")
                return

            for order_id, order in pending_orders.items():
                self.order_tracker.add(order)

            if self.logger:
                self.logger.info(f"Recovered {len(pending_orders)} pending orders from DB")

            # Re-queue orders that were in-flight when crash happened
            self._requeue_inflight_orders(pending_orders)

        except Exception as e:
            if self.logger:
                self.logger.error(f"Failed to recover from DB: {e}")

    def _requeue_inflight_orders(self, pending_orders: dict) -> None:
        """Re-queue orders that were mid-processing when crash happened."""
        for order_id, order in pending_orders.items():
            status = order.status

            # Orders waiting for RMS - resend to RMS
            if status == OrderStatus.RISK_PENDING:
                if self.logger:
                    self.logger.info(f"Re-queuing order {order_id} to RMS")
                # Will be sent after risk_requester is initialized
                self._pending_risk_requeue = self._pending_risk_requeue if hasattr(self, '_pending_risk_requeue') else []
                self._pending_risk_requeue.append(order)

            # Orders waiting for Execution - resend to Execution
            elif status == OrderStatus.EXECUTION_PENDING:
                if self.logger:
                    self.logger.info(f"Re-queuing order {order_id} to Execution")
                self._pending_exec_requeue = self._pending_exec_requeue if hasattr(self, '_pending_exec_requeue') else []
                self._pending_exec_requeue.append(order)

    def _process_requeue(self) -> None:
        """Send queued orders to RMS/Execution after recovery."""
        # Re-send to RMS
        if hasattr(self, '_pending_risk_requeue'):
            for order in self._pending_risk_requeue:
                self.risk_requester.send_request(order)
                if self.logger:
                    self.logger.info(f"Re-sent order {order.order_id} to RMS")
            del self._pending_risk_requeue

        # Re-send to Execution
        if hasattr(self, '_pending_exec_requeue'):
            for order in self._pending_exec_requeue:
                self.execution_requester.send_request(order)
                if self.logger:
                    self.logger.info(f"Re-sent order {order.order_id} to Execution")
            del self._pending_exec_requeue

    # ============================================================
    # MULTI-LEG CONSUMERS
    # ============================================================

    def _consume_multileg_risk_responses(self) -> None:
        """Consume multi-leg risk responses from RMS."""
        while self.running:
            try:
                for multileg_id, approved, rejection_reasons in self.multileg_risk_requester.consume_responses():
                    if not self.running:
                        break

                    multileg = self.multileg_tracker.get(multileg_id)
                    if not multileg:
                        if self.logger:
                            self.logger.warning(f"Unknown multileg response: {multileg_id}")
                        continue

                    if approved:
                        # All legs approved - send to Execution
                        multileg.status = MultilegStatus.RISK_APPROVED
                        for leg in multileg.legs:
                            leg.status = "RISK_APPROVED"

                        if self.logger:
                            self.logger.info(f"Multileg {multileg_id} approved by RMS")

                        # Send to Execution for parallel placement
                        multileg.status = MultilegStatus.EXECUTION_PENDING
                        for leg in multileg.legs:
                            leg.status = "EXECUTION_PENDING"

                        self.multileg_exec_requester.send_request(multileg)

                    else:
                        # Some legs rejected
                        multileg.status = MultilegStatus.RISK_REJECTED

                        # Update individual leg statuses
                        for leg in multileg.legs:
                            if leg.leg_id in rejection_reasons:
                                leg.status = "RISK_REJECTED"
                                leg.rejection_reason = rejection_reasons[leg.leg_id]
                            else:
                                leg.status = "RISK_APPROVED"

                        if self.logger:
                            self.logger.warning(
                                f"Multileg {multileg_id} rejected by RMS: {rejection_reasons}"
                            )

                        # Notify strategy
                        self._publish_multileg_update(multileg)

                    # Update state
                    self.client.save_multileg_state(multileg_id, multileg.to_dict())

            except redis.exceptions.ResponseError as e:
                if "UNBLOCKED" in str(e) or "no longer exists" in str(e):
                    if self.logger:
                        self.logger.warning(f"Multileg risk stream was reset, reconnecting...")
                    time.sleep(1)
                    continue
                log_exception(e, self.logger, component="OMS", message="Multileg risk consumer error")
                break
            except RedisConnectionException as e:
                log_exception(e, self.logger, component="OMS", message="Multileg risk consumer disconnected")
                break
            except Exception as e:
                log_exception(e, self.logger, component="OMS", message="Multileg risk consumer error")
                break

    def _consume_multileg_execution_responses(self) -> None:
        """Consume multi-leg execution responses."""
        while self.running:
            try:
                for response in self.multileg_exec_requester.consume_responses():
                    if not self.running:
                        break

                    (multileg_id, leg_id, status, filled_quantity,
                     filled_price, exchange_order_id, rejection_reason) = response

                    # Update leg in tracker
                    multileg = self.multileg_tracker.update_leg(
                        leg_id=leg_id,
                        status=status,
                        filled_quantity=filled_quantity,
                        filled_price=filled_price,
                        exchange_order_id=exchange_order_id,
                        rejection_reason=rejection_reason,
                    )

                    if not multileg:
                        if self.logger:
                            self.logger.warning(f"Unknown leg update: {leg_id}")
                        continue

                    if self.logger:
                        self.logger.info(
                            f"Leg {leg_id} of multileg {multileg_id}: {status} "
                            f"(filled: {filled_quantity} @ {filled_price})"
                        )

                    # Publish leg fill to Position Manager
                    if status == "FILLED":
                        leg = multileg.get_leg_by_id(leg_id)
                        if leg:
                            self._publish_leg_fill(multileg, leg)

                    # Check if all legs are complete
                    if multileg.is_complete():
                        if self.logger:
                            self.logger.info(
                                f"Multileg {multileg_id} complete: {multileg.status.value}"
                            )

                        # Mark complete in Redis
                        self.client.complete_multileg(multileg_id)

                        # Notify strategy
                        self._publish_multileg_update(multileg)

                    # Update state
                    self.client.save_multileg_state(multileg_id, multileg.to_dict())

            except redis.exceptions.ResponseError as e:
                if "UNBLOCKED" in str(e) or "no longer exists" in str(e):
                    if self.logger:
                        self.logger.warning(f"Multileg exec stream was reset, reconnecting...")
                    time.sleep(1)
                    continue
                log_exception(e, self.logger, component="OMS", message="Multileg exec consumer error")
                break
            except RedisConnectionException as e:
                log_exception(e, self.logger, component="OMS", message="Multileg exec consumer disconnected")
                break
            except Exception as e:
                log_exception(e, self.logger, component="OMS", message="Multileg exec consumer error")
                break

    def _publish_leg_fill(self, multileg: MultilegOrder, leg) -> None:
        """Publish leg fill to Position Manager."""
        fill_data = {
            "type": "MULTILEG_LEG_FILL",
            "multileg_id": multileg.multileg_id,
            "leg_id": leg.leg_id,
            "signal_id": multileg.signal_id,
            "strategy_id": multileg.strategy_id,
            "instrument_id": leg.instrument_id,
            "symbol": leg.symbol,
            "side": leg.side,
            "quantity": leg.filled_quantity,
            "price": leg.filled_price,
            "lots": leg.lots,
            "lot_size": leg.lot_size,
        }
        self.client.publish(
            stream=OMSConfig.STREAM_POSITION_UPDATES,
            data=fill_data
        )

    def _publish_multileg_update(self, multileg: MultilegOrder) -> None:
        """Publish multi-leg status update to Strategy."""
        update_data = {
            "type": "MULTILEG_UPDATE",
            "multileg_id": multileg.multileg_id,
            "signal_id": multileg.signal_id,
            "status": multileg.status.value,
            "num_legs": multileg.num_legs,
            "total_filled": multileg.total_filled,
            "total_value": multileg.total_value,
            "legs": [
                {
                    "leg_id": leg.leg_id,
                    "symbol": leg.symbol,
                    "side": leg.side,
                    "status": leg.status,
                    "filled_quantity": leg.filled_quantity,
                    "filled_price": leg.filled_price,
                    "rejection_reason": leg.rejection_reason,
                }
                for leg in multileg.legs
            ],
        }
        self.client.publish(
            stream=OMSConfig.STREAM_STRATEGY_UPDATES,
            data=update_data
        )

    def _check_kill_switch_on_startup(self) -> None:
        """Check if kill switch is active before starting.

        OMS is a critical process - if kill switch is active, we should not
        start accepting new orders until manually cleared.
        """
        try:
            active = self.client.redis.hget(KILL_SWITCH_KEY, "active")
            if active == "true" or active == b"true":
                kill_info = self.client.redis.hgetall(KILL_SWITCH_KEY)
                reason = kill_info.get("reason", kill_info.get(b"reason", "unknown"))

                if self.logger:
                    self.logger.critical("=" * 60)
                    self.logger.critical("KILL SWITCH ACTIVE - OMS CANNOT START")
                    self.logger.critical(f"Reason: {reason}")
                    self.logger.critical("To clear: redis-cli DEL rms:kill_switch")
                    self.logger.critical("=" * 60)

                raise RuntimeError(f"Kill switch active: {reason}")

        except RuntimeError:
            raise
        except Exception as e:
            if self.logger:
                self.logger.warning(f"Could not check kill switch: {e}")
