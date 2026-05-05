"""Risk Requester - Single responsibility: Send to RMS, receive response with crash recovery."""

from typing import Generator, Tuple, Optional, Callable
from src.shared.redis import HFTClient
from src.shared.redis.wrappers import ResilientConsumer, RecoveryConfig
from .order import Order, OrderStatus
from .config import OMSConfig


class RiskRequester:
    """Sends risk requests to RMS, receives responses with automatic crash recovery.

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
        self.requests_sent = 0
        self._on_reconnect = on_reconnect

        # Create resilient consumer for responses
        self._consumer = ResilientConsumer(
            client=client,
            stream=OMSConfig.STREAM_RISK_RESPONSES,
            group=OMSConfig.CONSUMER_GROUP,
            consumer_name="oms_risk_response_consumer",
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
            self.logger.info("[RISK_REQUESTER] Reconnected to Redis after crash recovery")
        if self._on_reconnect:
            self._on_reconnect()

    def send_request(self, order: Order) -> bool:
        """Send risk validation request."""
        try:
            self.client.publish(
                stream=OMSConfig.STREAM_RISK_REQUESTS,
                data=order.to_dict()
            )
            self.requests_sent += 1

            if self.logger:
                self.logger.debug(f"Risk request sent: {order.order_id}")

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Risk request failed: {e}")
            return False

    def consume_responses(self) -> Generator[Tuple[str, bool, str], None, None]:
        """
        Consume risk responses from RMS with automatic crash recovery.

        Yields:
            Tuple of (order_id, approved: bool, reason: str)
        """
        for message in self._consumer.consume(
            block_ms=OMSConfig.BLOCK_MS,
            count=10
        ):
            try:
                data = message.data
                order_id = data.get("order_id")
                approved = data.get("approved", False)
                reason = data.get("reason", "")

                yield order_id, approved, reason
                self._consumer.ack(message)

            except Exception as e:
                if self.logger:
                    self.logger.error(f"Invalid risk response: {e}")

    def stop(self) -> None:
        """Stop the consumer."""
        self._consumer.stop()

    def get_stats(self) -> dict:
        return {
            "requests_sent": self.requests_sent,
            "is_running": self._consumer.is_running
        }
