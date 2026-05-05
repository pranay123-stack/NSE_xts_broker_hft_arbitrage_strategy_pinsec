"""Tick Consumer - Single responsibility: Consume ticks from Redis with crash recovery."""

from typing import Generator, Optional, Callable
from src.shared.redis import HFTClient
from src.shared.redis.wrappers import ResilientConsumer, RecoveryConfig
from src.processes.market_data_process.tick import Tick
from .config import StrategyConfig


class TickConsumer:
    """Consumes ticks from Redis stream with automatic crash recovery.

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
        self.ticks_consumed = 0
        self._on_reconnect = on_reconnect

        # Create resilient consumer with recovery config
        self._consumer = ResilientConsumer(
            client=client,
            stream=StrategyConfig.STREAM_TICKS,
            group=StrategyConfig.CONSUMER_GROUP,
            consumer_name="strategy_tick_consumer",
            logger=logger,
            config=RecoveryConfig(
                max_reconnect_attempts=50,  # More attempts for HFT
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
            self.logger.info("[TICK_CONSUMER] Reconnected to Redis after crash recovery")
        if self._on_reconnect:
            self._on_reconnect()

    def consume(self) -> Generator[Tick, None, None]:
        """Consume ticks from Redis stream with automatic crash recovery."""
        for message in self._consumer.consume(
            block_ms=StrategyConfig.BLOCK_MS,
            count=10
        ):
            try:
                tick = Tick.from_dict(message.data)
                self.ticks_consumed += 1
                yield tick
                self._consumer.ack(message)

            except Exception as e:
                if self.logger:
                    self.logger.error(f"Invalid tick message: {e}")

    def stop(self) -> None:
        """Stop the consumer."""
        self._consumer.stop()

    def get_stats(self) -> dict:
        return {
            "ticks_consumed": self.ticks_consumed,
            "is_running": self._consumer.is_running
        }
