"""Multi-leg Execution Requester - Single responsibility: Send multi-leg orders to Execution with crash recovery."""

from typing import Generator, Tuple, Optional, Callable
from src.shared.redis import HFTClient
from src.shared.redis.wrappers import ResilientConsumer, RecoveryConfig
from .multileg_order import MultilegOrder
from .config import OMSConfig


class MultilegExecutionRequester:
    """Sends multi-leg orders to Execution for parallel placement with automatic crash recovery.

    Uses ResilientConsumer for:
    - Auto-reconnect on Redis connection loss
    - Stream recreation on Redis crash/restart
    - Exponential backoff for retries
    """

    def __init__(
        self,
        client: HFTClient,
        logger=None,
        on_reconnect: Optional[Callable] = None
    ):
        self.client = client
        self.logger = logger
        self._on_reconnect = on_reconnect

        # Create resilient consumer for responses
        self._consumer = ResilientConsumer(
            client=client,
            stream=OMSConfig.STREAM_EXECUTION_RESPONSES,
            group=OMSConfig.CONSUMER_GROUP,
            consumer_name="oms_multileg_exec_consumer",
            logger=logger,
            config=RecoveryConfig(
                max_reconnect_attempts=50,
                reconnect_delay_seconds=0.5,
                backoff_multiplier=1.5,
                max_backoff_seconds=10.0,
                stream_recreate_on_missing=True
            ),
            on_reconnect=self._handle_reconnect
        )

    def _handle_reconnect(self) -> None:
        """Handle reconnection - notify handler if callback provided."""
        if self.logger:
            self.logger.info("[MULTILEG_EXEC_REQUESTER] Reconnected to Redis after crash recovery")
        if self._on_reconnect:
            self._on_reconnect()

    def send_request(self, multileg: MultilegOrder) -> bool:
        """Send multi-leg order to Execution.

        Execution will place all legs in parallel.

        Args:
            multileg: Multi-leg order with all legs

        Returns:
            True if sent successfully
        """
        try:
            request = {
                "type": "MULTILEG",
                "multileg_id": multileg.multileg_id,
                "signal_id": multileg.signal_id,
                "strategy_id": multileg.strategy_id,
                "num_legs": multileg.num_legs,
                "legs": [
                    {
                        "leg_id": leg.leg_id,
                        "leg_number": leg.leg_number,
                        "instrument_id": leg.instrument_id,
                        "symbol": leg.symbol,
                        "side": leg.side,
                        "quantity": leg.quantity,
                        "lots": leg.lots,
                        "lot_size": leg.lot_size,
                        "price": leg.price,
                        "order_type": leg.order_type,
                    }
                    for leg in multileg.legs
                ],
            }

            self.client.publish(
                stream=OMSConfig.STREAM_EXECUTION_REQUESTS,
                data=request
            )

            if self.logger:
                self.logger.info(
                    f"Sent multileg {multileg.multileg_id} to Execution "
                    f"({multileg.num_legs} legs)"
                )

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Failed to send multileg to Execution: {e}")
            return False

    def consume_responses(self) -> Generator[Tuple[str, str, str, int, float, str, str], None, None]:
        """Consume multi-leg execution responses with automatic crash recovery.

        Yields:
            (multileg_id, leg_id, status, filled_quantity, filled_price,
             exchange_order_id, rejection_reason)
        """
        for message in self._consumer.consume(
            block_ms=OMSConfig.BLOCK_MS,
            count=10
        ):
            try:
                data = message.data

                # Check if this is a multi-leg response
                if data.get("type") == "MULTILEG_LEG_UPDATE":
                    multileg_id = data["multileg_id"]
                    leg_id = data["leg_id"]
                    status = data.get("status", "")
                    filled_quantity = data.get("filled_quantity", 0)
                    filled_price = data.get("filled_price", 0.0)
                    exchange_order_id = data.get("exchange_order_id", "")
                    rejection_reason = data.get("rejection_reason", "")

                    self._consumer.ack(message)

                    yield (
                        multileg_id,
                        leg_id,
                        status,
                        filled_quantity,
                        filled_price,
                        exchange_order_id,
                        rejection_reason,
                    )

            except Exception as e:
                if self.logger:
                    self.logger.error(f"Invalid multileg execution response: {e}")

    def stop(self) -> None:
        """Stop the consumer."""
        self._consumer.stop()

    def get_stats(self) -> dict:
        return {"is_running": self._consumer.is_running}
