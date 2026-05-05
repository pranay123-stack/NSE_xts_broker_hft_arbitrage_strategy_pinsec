"""
Resilient Consumer - Redis Stream Consumer with Crash Recovery
==============================================================

Provides automatic reconnection and stream recovery for Redis crashes.

Usage:
    from src.shared.redis.wrappers import ResilientConsumer

    consumer = ResilientConsumer(
        client=hft_client,
        stream="xts:ticks",
        group="strategy_group",
        consumer_name="strategy_1",
        logger=logger
    )

    # Consume with automatic reconnection
    for message in consumer.consume():
        process(message)
        consumer.ack(message)
"""

import time
import redis
from typing import Generator, Optional, Callable
from dataclasses import dataclass

from src.shared.error_management import (
    RedisConnectionException,
    RedisStreamException,
    log_exception,
)


@dataclass
class RecoveryConfig:
    """Recovery configuration"""
    max_reconnect_attempts: int = 10
    reconnect_delay_seconds: float = 1.0
    backoff_multiplier: float = 2.0
    max_backoff_seconds: float = 30.0
    stream_recreate_on_missing: bool = True


class ResilientConsumer:
    """
    Redis Stream Consumer with Automatic Recovery

    Features:
    - Auto-reconnect on connection loss
    - Stream recreation on "stream no longer exists"
    - Exponential backoff for retries
    - Configurable recovery behavior
    """

    def __init__(
        self,
        client,  # HFTClient
        stream: str,
        group: str,
        consumer_name: str,
        logger=None,
        config: Optional[RecoveryConfig] = None,
        on_reconnect: Optional[Callable] = None
    ):
        """
        Initialize resilient consumer.

        Args:
            client: HFTClient instance
            stream: Redis stream name
            group: Consumer group name
            consumer_name: Consumer name
            logger: Logger instance
            config: Recovery configuration
            on_reconnect: Callback after successful reconnection
        """
        self.client = client
        self.stream = stream
        self.group = group
        self.consumer_name = consumer_name
        self.logger = logger
        self.config = config or RecoveryConfig()
        self.on_reconnect = on_reconnect

        self._running = True
        self._consecutive_failures = 0

    def consume(self, block_ms: int = 100, count: int = 10) -> Generator:
        """
        Consume messages with automatic recovery.

        Yields:
            StreamMessage objects
        """
        while self._running:
            try:
                # Ensure consumer group exists
                self._ensure_consumer_group()

                # Consume messages
                for message in self.client.stream.consume(
                    stream=self.stream,
                    group=self.group,
                    consumer=self.consumer_name,
                    block_ms=block_ms,
                    count=count,
                    recover_pending=True
                ):
                    self._consecutive_failures = 0
                    yield message

            except redis.exceptions.ResponseError as e:
                error_msg = str(e).lower()

                if "nogroup" in error_msg or "no longer exists" in error_msg:
                    # Stream or group was deleted (Redis crash/restart)
                    if self.logger:
                        self.logger.warning(f"Stream/group missing: {e}")
                    self._handle_stream_missing()

                elif "unblocked" in error_msg:
                    # Client was unblocked (Redis shutdown)
                    if self.logger:
                        self.logger.warning(f"Consumer unblocked: {e}")
                    self._handle_reconnect()

                else:
                    # Unknown Redis error
                    if self.logger:
                        self.logger.error(f"Redis error: {e}")
                    self._handle_reconnect()

            except redis.ConnectionError as e:
                if self.logger:
                    self.logger.error(f"Redis connection lost: {e}")
                self._handle_reconnect()

            except Exception as e:
                if self.logger:
                    self.logger.error(f"Unexpected error in consume: {e}")
                self._handle_reconnect()

    def _ensure_consumer_group(self) -> None:
        """Ensure consumer group exists, create if missing."""
        try:
            self.client.create_consumer_group(self.stream, self.group)
        except Exception as e:
            if "BUSYGROUP" not in str(e):
                if self.logger:
                    self.logger.warning(f"Failed to create consumer group: {e}")

    def _handle_stream_missing(self) -> None:
        """Handle missing stream/group - recreate if configured."""
        if not self.config.stream_recreate_on_missing:
            self._running = False
            return

        try:
            if self.logger:
                self.logger.info(f"Recreating stream/group: {self.stream}/{self.group}")

            # Create stream with empty entry if it doesn't exist
            self.client.redis.xadd(self.stream, {"_init": "1"}, maxlen=10000)

            # Create consumer group
            try:
                self.client.redis.xgroup_create(
                    self.stream,
                    self.group,
                    id='0',
                    mkstream=True
                )
            except redis.ResponseError as e:
                if "BUSYGROUP" not in str(e):
                    raise

            if self.logger:
                self.logger.info(f"Stream/group recreated successfully")

            time.sleep(1)  # Brief pause before continuing

        except Exception as e:
            if self.logger:
                self.logger.error(f"Failed to recreate stream/group: {e}")
            self._handle_reconnect()

    def _handle_reconnect(self) -> None:
        """Handle reconnection with exponential backoff."""
        self._consecutive_failures += 1

        if self._consecutive_failures > self.config.max_reconnect_attempts:
            if self.logger:
                self.logger.error(
                    f"Max reconnect attempts ({self.config.max_reconnect_attempts}) reached"
                )
            self._running = False
            return

        # Calculate backoff
        delay = min(
            self.config.reconnect_delay_seconds * (self.config.backoff_multiplier ** (self._consecutive_failures - 1)),
            self.config.max_backoff_seconds
        )

        if self.logger:
            self.logger.info(
                f"Reconnecting in {delay:.1f}s (attempt {self._consecutive_failures}/"
                f"{self.config.max_reconnect_attempts})"
            )

        time.sleep(delay)

        # Attempt reconnection
        try:
            success = self.client.reconnect()
            if success:
                if self.logger:
                    self.logger.info("Redis reconnection successful")

                # Call reconnect callback if provided
                if self.on_reconnect:
                    self.on_reconnect()

            else:
                if self.logger:
                    self.logger.warning("Redis reconnection failed")

        except Exception as e:
            if self.logger:
                self.logger.error(f"Reconnection error: {e}")

    def ack(self, message) -> bool:
        """Acknowledge message."""
        try:
            self.client.ack(message, self.group)
            return True
        except Exception as e:
            if self.logger:
                self.logger.error(f"Failed to ack message: {e}")
            return False

    def stop(self) -> None:
        """Stop the consumer."""
        self._running = False

    @property
    def is_running(self) -> bool:
        """Check if consumer is running."""
        return self._running


__all__ = ['ResilientConsumer', 'RecoveryConfig']
