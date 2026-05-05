"""Handler - Single responsibility: Main loop coordination."""

import threading
from typing import Optional, Dict
from src.shared.redis import HFTClient, HFTOptimizedClient, HFT_ULTRALOW_LATENCY
from src.shared.error_management import log_exception, RedisConnectionException
from .config import ExecutionConfig
from .execution_response import ExecutionResponse, ExecutionStatus
from .xts_interactive import XTSInteractive
from .order_placer import OrderPlacer
from .order_modifier import OrderModifier
from .order_canceller import OrderCanceller
from .order_consumer import OrderConsumer
from .response_publisher import ResponsePublisher
from .price_service import PriceService
from .parallel_executor import ParallelExecutor
from .multileg_consumer import MultilegConsumer
from .multileg_response_publisher import MultilegResponsePublisher


class ExecutionHandler:
    """Main handler - coordinates all components."""

    def __init__(self, logger=None):
        self.logger = logger
        self.running = False

        # Components - Single leg
        self.client: Optional[HFTClient] = None
        self.hft_client: Optional[HFTOptimizedClient] = None  # Ultra-low latency client
        self.xts: Optional[XTSInteractive] = None
        self.order_placer: Optional[OrderPlacer] = None
        self.order_modifier: Optional[OrderModifier] = None
        self.order_canceller: Optional[OrderCanceller] = None
        self.order_consumer: Optional[OrderConsumer] = None
        self.response_publisher: Optional[ResponsePublisher] = None
        self.price_service: Optional[PriceService] = None

        # Components - Multi-leg
        self.parallel_executor: Optional[ParallelExecutor] = None
        self.multileg_consumer: Optional[MultilegConsumer] = None
        self.multileg_publisher: Optional[MultilegResponsePublisher] = None

        # Track pending orders (order_id -> exchange_order_id)
        self.pending_orders: Dict[str, str] = {}

        # Track pending multi-leg orders (leg_id -> (multileg_id, exchange_order_id))
        self.pending_multileg_orders: Dict[str, tuple] = {}

    def start(self) -> None:
        """Start execution handler."""
        if self.logger:
            self.logger.info("=" * 60)
            self.logger.info("STARTING EXECUTION")
            self.logger.info("=" * 60)

        # Initialize standard Redis client (for single-leg and state)
        self.client = HFTClient(
            host=ExecutionConfig.REDIS_HOST,
            port=ExecutionConfig.REDIS_PORT,
            process_name="execution",
            logger=self.logger
        )

        # Initialize HFT Optimized client (for multi-leg ultra-low latency)
        self.hft_client = HFTOptimizedClient(
            host=ExecutionConfig.REDIS_HOST,
            port=ExecutionConfig.REDIS_PORT,
            process_name="execution_hft",
            config=HFT_ULTRALOW_LATENCY,
            logger=self.logger
        )

        # Crash recovery
        recovery = self.client.startup_recovery()
        if recovery.get("crash_detected"):
            if self.logger:
                self.logger.warning("Crash detected - checking pending orders")

        # Initialize XTS
        self.xts = XTSInteractive(
            on_order_update=self._on_order_update,
            logger=self.logger
        )

        if not self.xts.authenticate():
            raise RuntimeError("XTS authentication failed")

        if not self.xts.connect_websocket():
            raise RuntimeError("XTS WebSocket connection failed")

        # Initialize components - Single leg
        self.order_placer = OrderPlacer(self.xts, self.logger)
        self.order_modifier = OrderModifier(self.xts, self.logger)
        self.order_canceller = OrderCanceller(self.xts, self.logger)
        self.order_consumer = OrderConsumer(self.client, self.logger)
        self.response_publisher = ResponsePublisher(self.client, self.logger)
        self.price_service = PriceService(self.client, self.logger)

        # Initialize components - Multi-leg (use HFT optimized client)
        self.parallel_executor = ParallelExecutor(max_workers=5, logger=self.logger)
        self.multileg_consumer = MultilegConsumer(self.client, self.logger)
        self.multileg_publisher = MultilegResponsePublisher(self.client, self.logger)

        # Create consumer group
        self.client.create_consumer_group(
            ExecutionConfig.STREAM_EXECUTION_REQUESTS,
            ExecutionConfig.CONSUMER_GROUP
        )

        # Start consumer threads
        self.running = True
        self._start_consumers()

    def stop(self) -> None:
        """Stop execution handler."""
        if self.logger:
            self.logger.info("Stopping Execution...")

        self.running = False

        if self.parallel_executor:
            self.parallel_executor.shutdown()

        if self.xts:
            self.xts.disconnect()

        # Log latency stats before shutdown
        if self.hft_client:
            stats = self.hft_client.get_latency_stats()
            if self.logger:
                self.logger.info(f"HFT latency stats: {stats}")
            self.hft_client.disconnect()

        if self.client:
            self.client.graceful_shutdown()

        if self.logger:
            self.logger.info("Execution stopped")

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
        """Main loop - consume orders, execute via XTS."""
        try:
            for order in self.order_consumer.consume():
                if not self.running:
                    break

                # Place order
                response = self.order_placer.place(order)

                # Track pending order
                if response.status == ExecutionStatus.PLACED:
                    self.pending_orders[order.get("order_id")] = response.exchange_order_id
                else:
                    # Immediate rejection - publish response
                    self.response_publisher.publish(response)

                # Heartbeat
                self.client.update_heartbeat()

        except KeyboardInterrupt:
            self.stop()

        except RedisConnectionException as e:
            log_exception(e, self.logger, component="Execution", message="Redis connection lost")
            self.stop()

        except Exception as e:
            log_exception(e, self.logger, component="Execution", message="Fatal error")
            self.stop()

    def _on_order_update(self, data: dict) -> None:
        """Handle order update from XTS WebSocket."""
        try:
            exchange_order_id = str(data.get("AppOrderID", ""))
            status = data.get("OrderStatus", "")

            # Check if this is a multi-leg order
            if exchange_order_id in [v[1] for v in self.pending_multileg_orders.values()]:
                self._handle_multileg_order_update(exchange_order_id, status, data)
                return

            # Find our order_id (single leg)
            order_id = None
            for oid, eoid in self.pending_orders.items():
                if eoid == exchange_order_id:
                    order_id = oid
                    break

            if not order_id:
                return  # Not our order

            if status == "Filled":
                response = ExecutionResponse.filled(
                    order_id=order_id,
                    filled_quantity=int(data.get("OrderQuantity", 0)),
                    filled_price=float(data.get("OrderAverageTradedPrice", 0)),
                    exchange_order_id=exchange_order_id,
                )
                self.pending_orders.pop(order_id, None)

            elif status == "Rejected":
                response = ExecutionResponse.rejected(
                    order_id=order_id,
                    reason=data.get("CancelRejectReason", "Unknown rejection"),
                )
                self.pending_orders.pop(order_id, None)

            elif status == "Cancelled":
                response = ExecutionResponse(
                    order_id=order_id,
                    status=ExecutionStatus.CANCELLED,
                    exchange_order_id=exchange_order_id,
                )
                self.pending_orders.pop(order_id, None)

            else:
                return  # Intermediate status, wait for final

            # Publish response to OMS
            self.response_publisher.publish(response)

            if self.logger:
                self.logger.info(f"Order update: {order_id} -> {status}")

        except Exception as e:
            if self.logger:
                self.logger.error(f"Order update processing error: {e}")

    # ============================================================
    # MULTI-LEG EXECUTION
    # ============================================================

    def _run_multileg(self) -> None:
        """Multi-leg loop - consume multileg orders, execute in parallel."""
        try:
            for request in self.multileg_consumer.consume():
                if not self.running:
                    break

                multileg_id = request.get("multileg_id")
                legs = request.get("legs", [])

                if self.logger:
                    self.logger.info(
                        f"Received multileg {multileg_id} with {len(legs)} legs"
                    )

                # Execute all legs in parallel
                results = self.parallel_executor.execute_all_legs(
                    multileg_id=multileg_id,
                    legs=legs,
                    place_order_fn=self._place_leg_order,
                )

                # Process results and publish updates
                for leg_id, result in results.items():
                    if result.success:
                        # Track pending order for WebSocket updates
                        self.pending_multileg_orders[leg_id] = (
                            multileg_id,
                            result.exchange_order_id,
                        )

                    # Publish placement result
                    self.multileg_publisher.publish_placement_result(
                        multileg_id=multileg_id,
                        leg_id=leg_id,
                        success=result.success,
                        exchange_order_id=result.exchange_order_id,
                        rejection_reason=result.rejection_reason,
                    )

                # Heartbeat
                self.client.update_heartbeat()

        except KeyboardInterrupt:
            pass  # Will be caught by main thread

        except RedisConnectionException as e:
            log_exception(e, self.logger, component="Execution", message="Multileg Redis connection lost")

        except Exception as e:
            log_exception(e, self.logger, component="Execution", message="Multileg fatal error")

    def _place_leg_order(self, leg: dict) -> tuple:
        """Place a single leg order via XTS.

        Args:
            leg: Leg order dict

        Returns:
            (success, exchange_order_id, rejection_reason)
        """
        try:
            # Build order request for XTS
            order_request = {
                "exchangeSegment": "NSEFO",  # F&O segment
                "exchangeInstrumentID": leg.get("instrument_id"),
                "productType": ExecutionConfig.PRODUCT_TYPE,
                "orderType": leg.get("order_type", "MARKET"),
                "orderSide": leg.get("side"),
                "timeInForce": ExecutionConfig.TIME_IN_FORCE,
                "disclosedQuantity": 0,
                "orderQuantity": leg.get("quantity"),
                "limitPrice": leg.get("price", 0),
                "stopPrice": 0,
                "orderUniqueIdentifier": leg.get("leg_id"),
            }

            # Place via XTS
            response = self.xts.place_order(order_request)

            if response and response.get("type") == "success":
                exchange_order_id = str(response.get("result", {}).get("AppOrderID", ""))
                return (True, exchange_order_id, "")
            else:
                reason = response.get("description", "Order placement failed")
                return (False, "", reason)

        except Exception as e:
            return (False, "", str(e))

    def _handle_multileg_order_update(
        self,
        exchange_order_id: str,
        status: str,
        data: dict
    ) -> None:
        """Handle WebSocket update for multi-leg order."""
        # Find the leg_id
        leg_id = None
        multileg_id = None
        for lid, (mid, eoid) in self.pending_multileg_orders.items():
            if eoid == exchange_order_id:
                leg_id = lid
                multileg_id = mid
                break

        if not leg_id:
            return

        if status == "Filled":
            filled_quantity = int(data.get("OrderQuantity", 0))
            filled_price = float(data.get("OrderAverageTradedPrice", 0))

            self.multileg_publisher.publish_leg_update(
                multileg_id=multileg_id,
                leg_id=leg_id,
                status="FILLED",
                filled_quantity=filled_quantity,
                filled_price=filled_price,
                exchange_order_id=exchange_order_id,
            )

            # Remove from pending
            self.pending_multileg_orders.pop(leg_id, None)

            if self.logger:
                self.logger.info(
                    f"Multileg leg filled: {leg_id} @ {filled_price} x {filled_quantity}"
                )

        elif status == "Rejected":
            reason = data.get("CancelRejectReason", "Unknown rejection")

            self.multileg_publisher.publish_leg_update(
                multileg_id=multileg_id,
                leg_id=leg_id,
                status="REJECTED",
                rejection_reason=reason,
            )

            # Remove from pending
            self.pending_multileg_orders.pop(leg_id, None)

            if self.logger:
                self.logger.warning(f"Multileg leg rejected: {leg_id} - {reason}")

        elif status == "Cancelled":
            self.multileg_publisher.publish_leg_update(
                multileg_id=multileg_id,
                leg_id=leg_id,
                status="CANCELLED",
                exchange_order_id=exchange_order_id,
            )

            # Remove from pending
            self.pending_multileg_orders.pop(leg_id, None)

            if self.logger:
                self.logger.info(f"Multileg leg cancelled: {leg_id}")
