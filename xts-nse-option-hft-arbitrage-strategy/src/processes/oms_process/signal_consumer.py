"""Signal Consumer - Single responsibility: Consume signals from Strategy with crash recovery."""

from typing import Generator, Optional, Callable
from src.shared.redis import HFTClient
from src.shared.redis.wrappers import ResilientConsumer, RecoveryConfig
from src.processes.strategy_process.signal import Signal
from .config import OMSConfig


class SignalConsumer:
    """Consumes signals from Strategy with automatic crash recovery.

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
        self.signals_consumed = 0
        self._on_reconnect = on_reconnect

        # Create resilient consumer with recovery config
        self._consumer = ResilientConsumer(
            client=client,
            stream=OMSConfig.STREAM_SIGNALS,
            group=OMSConfig.CONSUMER_GROUP,
            consumer_name="oms_signal_consumer",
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
            self.logger.info("[SIGNAL_CONSUMER] Reconnected to Redis after crash recovery")
        if self._on_reconnect:
            self._on_reconnect()

    def consume(self) -> Generator[Signal, None, None]:
        """Consume signals from Redis stream with automatic crash recovery."""
        for message in self._consumer.consume(
            block_ms=OMSConfig.BLOCK_MS,
            count=10
        ):
            try:
                signal = Signal.from_dict(message.data)
                self.signals_consumed += 1
                yield signal
                self._consumer.ack(message)

            except Exception as e:
                if self.logger:
                    self.logger.error(f"Invalid signal message: {e}")

    def stop(self) -> None:
        """Stop the consumer."""
        self._consumer.stop()

    def get_stats(self) -> dict:
        return {
            "signals_consumed": self.signals_consumed,
            "is_running": self._consumer.is_running
        }
