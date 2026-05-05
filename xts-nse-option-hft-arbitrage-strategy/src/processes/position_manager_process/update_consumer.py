"""Update Consumer - Single responsibility: Consume position updates from OMS with crash recovery."""

from typing import Generator, Optional, Callable
from src.shared.redis import HFTClient
from src.shared.redis.wrappers import ResilientConsumer, RecoveryConfig
from .config import PositionManagerConfig


class UpdateConsumer:
    """Consumes position updates from OMS with automatic crash recovery.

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
        self.updates_consumed = 0
        self._on_reconnect = on_reconnect

        # Create resilient consumer with recovery config
        self._consumer = ResilientConsumer(
            client=client,
            stream=PositionManagerConfig.STREAM_POSITION_UPDATES,
            group=PositionManagerConfig.CONSUMER_GROUP,
            consumer_name="position_update_consumer",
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
            self.logger.info("[UPDATE_CONSUMER] Reconnected to Redis after crash recovery")
        if self._on_reconnect:
            self._on_reconnect()

    def consume(self) -> Generator[dict, None, None]:
        """Consume position updates from Redis stream with automatic crash recovery."""
        for message in self._consumer.consume(
            block_ms=PositionManagerConfig.BLOCK_MS,
            count=10
        ):
            try:
                self.updates_consumed += 1
                yield message.data
                self._consumer.ack(message)

            except Exception as e:
                if self.logger:
                    self.logger.error(f"Invalid position update: {e}")

    def stop(self) -> None:
        """Stop the consumer."""
        self._consumer.stop()

    def get_stats(self) -> dict:
        return {
            "updates_consumed": self.updates_consumed,
            "is_running": self._consumer.is_running
        }
