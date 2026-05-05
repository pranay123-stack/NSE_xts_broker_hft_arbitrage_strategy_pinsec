"""Order Consumer - Single responsibility: Consume orders from OMS with crash recovery."""

from typing import Generator, Optional, Callable
from src.shared.redis import HFTClient
from src.shared.redis.wrappers import ResilientConsumer, RecoveryConfig
from .config import ExecutionConfig


class OrderConsumer:
    """Consumes execution requests from OMS with automatic crash recovery.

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
        self.orders_consumed = 0
        self._on_reconnect = on_reconnect

        # Create resilient consumer with recovery config
        self._consumer = ResilientConsumer(
            client=client,
            stream=ExecutionConfig.STREAM_EXECUTION_REQUESTS,
            group=ExecutionConfig.CONSUMER_GROUP,
            consumer_name="execution_order_consumer",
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
            self.logger.info("[ORDER_CONSUMER] Reconnected to Redis after crash recovery")
        if self._on_reconnect:
            self._on_reconnect()

    def consume(self) -> Generator[dict, None, None]:
        """Consume execution requests from Redis stream with automatic crash recovery."""
        for message in self._consumer.consume(
            block_ms=100,  # Execution needs fast response
            count=10
        ):
            try:
                self.orders_consumed += 1
                yield message.data
                self._consumer.ack(message)

            except Exception as e:
                if self.logger:
                    self.logger.error(f"Invalid execution request: {e}")

    def stop(self) -> None:
        """Stop the consumer."""
        self._consumer.stop()

    def get_stats(self) -> dict:
        return {
            "orders_consumed": self.orders_consumed,
            "is_running": self._consumer.is_running
        }
