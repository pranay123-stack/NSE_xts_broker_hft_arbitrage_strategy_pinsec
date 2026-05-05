"""Execution Requester - Single responsibility: Send to Execution, receive response with crash recovery."""

from typing import Generator, Tuple, Optional, Callable
from src.shared.redis import HFTClient
from src.shared.redis.wrappers import ResilientConsumer, RecoveryConfig
from .order import Order
from .config import OMSConfig


class ExecutionRequester:
    """Sends execution requests, receives responses with automatic crash recovery.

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
            stream=OMSConfig.STREAM_EXECUTION_RESPONSES,
            group=OMSConfig.CONSUMER_GROUP,
            consumer_name="oms_execution_response_consumer",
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
            self.logger.info("[EXECUTION_REQUESTER] Reconnected to Redis after crash recovery")
        if self._on_reconnect:
            self._on_reconnect()

    def send_request(self, order: Order) -> bool:
        """Send execution request."""
        try:
            self.client.publish(
                stream=OMSConfig.STREAM_EXECUTION_REQUESTS,
                data=order.to_dict()
            )
            self.requests_sent += 1

            if self.logger:
                self.logger.debug(f"Execution request sent: {order.order_id}")

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Execution request failed: {e}")
            return False

    def consume_responses(self) -> Generator[dict, None, None]:
        """
        Consume execution responses with automatic crash recovery.

        Yields:
            Response dict with:
            - order_id: str
            - status: str (FILLED, REJECTED, etc.)
            - filled_quantity: int
            - filled_price: float
            - exchange_order_id: str
            - rejection_reason: Optional[str]
        """
        for message in self._consumer.consume(
            block_ms=OMSConfig.BLOCK_MS,
            count=10
        ):
            try:
                yield message.data
                self._consumer.ack(message)

            except Exception as e:
                if self.logger:
                    self.logger.error(f"Invalid execution response: {e}")

    def stop(self) -> None:
        """Stop the consumer."""
        self._consumer.stop()

    def get_stats(self) -> dict:
        return {
            "requests_sent": self.requests_sent,
            "is_running": self._consumer.is_running
        }
