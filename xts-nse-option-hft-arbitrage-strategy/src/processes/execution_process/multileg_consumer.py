"""Multi-leg Consumer - Single responsibility: Consume multi-leg execution requests with crash recovery."""

from typing import Generator, Optional, Callable
from src.shared.redis import HFTClient
from src.shared.redis.wrappers import ResilientConsumer, RecoveryConfig
from .config import ExecutionConfig


class MultilegConsumer:
    """Consumes multi-leg execution requests from OMS with automatic crash recovery.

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

        # Create resilient consumer with recovery config
        self._consumer = ResilientConsumer(
            client=client,
            stream=ExecutionConfig.STREAM_EXECUTION_REQUESTS,
            group=ExecutionConfig.CONSUMER_GROUP,
            consumer_name="execution_multileg_consumer",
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
            self.logger.info("[MULTILEG_CONSUMER] Reconnected to Redis after crash recovery")
        if self._on_reconnect:
            self._on_reconnect()

    def consume(self) -> Generator[dict, None, None]:
        """Consume multi-leg execution requests with automatic crash recovery.

        Yields:
            Multi-leg request dict with:
            - type: "MULTILEG"
            - multileg_id: str
            - signal_id: str
            - strategy_id: str
            - num_legs: int
            - legs: list of leg dicts
        """
        for message in self._consumer.consume(
            block_ms=100,  # Fast response for execution
            count=10
        ):
            try:
                data = message.data

                # Check if this is a multi-leg request
                if data.get("type") == "MULTILEG" and "legs" in data:
                    yield data
                    self._consumer.ack(message)

            except Exception as e:
                if self.logger:
                    self.logger.error(f"Invalid multileg request: {e}")

    def stop(self) -> None:
        """Stop the consumer."""
        self._consumer.stop()

    def get_stats(self) -> dict:
        return {"is_running": self._consumer.is_running}
