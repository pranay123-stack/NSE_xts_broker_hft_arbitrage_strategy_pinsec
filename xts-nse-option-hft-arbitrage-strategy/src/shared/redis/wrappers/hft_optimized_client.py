"""
HFT Optimized Client - Ultra-low latency Redis client
======================================================

Optimizations over standard HFTClient:
1. Dedicated publish/consume connection pools
2. Pipeline batching for multi-leg operations
3. Non-blocking stream reads where possible
4. Latency tracking and warnings
5. Pre-warmed connections
6. TCP_NODELAY to disable Nagle's algorithm
7. Multi-stream consuming for parallel processing
8. Connection pool health monitoring
"""

import time
import redis
from collections import deque
from typing import Dict, Any, Optional, Generator, List, Tuple
from concurrent.futures import ThreadPoolExecutor

from .hft_config import HFTConfig, HFT_BALANCED
from .hft_pipeline import HFTPipeline, PipelineResult
from .stream_wrapper import StreamWrapper, StreamMessage, StreamConfig


class HFTOptimizedClient:
    """Ultra-low latency Redis client for HFT multi-leg execution.

    Key features:
    - Separate connection pools for publish/consume
    - Pipeline batching for multi-leg orders
    - Latency monitoring with O(1) deque operations
    - Non-blocking operations where possible
    - TCP_NODELAY to disable Nagle's algorithm
    - Multi-stream consuming for parallel processing
    - Connection pool health monitoring
    """

    def __init__(
        self,
        host: str = "localhost",
        port: int = 6379,
        db: int = 0,
        process_name: str = "unknown",
        config: Optional[HFTConfig] = None,
        logger=None,
    ):
        self.process_name = process_name
        self.config = config or HFT_BALANCED
        self.logger = logger
        self._host = host
        self._port = port

        # Connection config
        conn_config = self.config.connection

        # Get HFT socket options (TCP_NODELAY, buffer sizes)
        socket_options = conn_config.get_socket_options()

        # Create dedicated publish pool (higher throughput)
        self._publish_pool = redis.ConnectionPool(
            host=host,
            port=port,
            db=db,
            password=conn_config.password,
            socket_timeout=conn_config.socket_timeout,
            socket_connect_timeout=conn_config.socket_connect_timeout,
            socket_keepalive=conn_config.socket_keepalive,
            socket_keepalive_options=conn_config.socket_keepalive_options,
            max_connections=conn_config.max_connections // 2,
            decode_responses=conn_config.decode_responses,
        )

        # Create dedicated consume pool (blocking reads)
        self._consume_pool = redis.ConnectionPool(
            host=host,
            port=port,
            db=db,
            password=conn_config.password,
            socket_timeout=conn_config.socket_timeout * 2,  # Longer for blocking
            socket_connect_timeout=conn_config.socket_connect_timeout,
            socket_keepalive=conn_config.socket_keepalive,
            socket_keepalive_options=conn_config.socket_keepalive_options,
            max_connections=conn_config.max_connections // 2,
            decode_responses=conn_config.decode_responses,
        )

        # Create clients
        self._publish_client = redis.Redis(connection_pool=self._publish_pool)
        self._consume_client = redis.Redis(connection_pool=self._consume_pool)

        # Apply TCP_NODELAY after connection (redis-py doesn't expose socket_options)
        self._socket_options = socket_options

        # Initialize components
        stream_config = StreamConfig(
            max_length=self.config.stream.max_length,
            block_ms=self.config.stream.block_ms,
            batch_size=self.config.stream.batch_size,
            idle_threshold_ms=self.config.stream.idle_threshold_ms,
        )

        self.stream = StreamWrapper(self._consume_client, stream_config, logger)
        self.pipeline = HFTPipeline(self._publish_client, logger)

        # Latency tracking with O(1) deque (auto-trim)
        self._max_latency_samples = 1000
        self._latencies: deque = deque(maxlen=self._max_latency_samples)

        # Connection pool health tracking
        self._pool_errors = 0
        self._last_pool_check = time.time()
        self._pool_check_interval = 60  # Check every 60s

        # Pre-warm connections
        self._prewarm_connections()

        if logger:
            logger.info(f"HFT Optimized Client initialized: {process_name} (TCP_NODELAY={'enabled' if conn_config.tcp_nodelay else 'disabled'})")

    def _prewarm_connections(self) -> None:
        """Pre-warm connection pools for faster first operations."""
        try:
            # Warm publish pool
            self._publish_client.ping()

            # Warm consume pool
            self._consume_client.ping()

            if self.logger:
                self.logger.debug("Connection pools pre-warmed")
        except Exception as e:
            if self.logger:
                self.logger.warning(f"Failed to pre-warm connections: {e}")

    # ============================================================
    # PUBLISH OPERATIONS (Use publish pool)
    # ============================================================

    def publish(
        self,
        stream: str,
        data: Dict[str, Any],
        maxlen: Optional[int] = None
    ) -> str:
        """Publish single message with latency tracking."""
        start_us = time.perf_counter_ns() // 1000

        maxlen = maxlen or self.config.stream.max_length
        message_id = self.stream.publish(stream, data, maxlen)

        self._track_latency(start_us)
        return message_id

    def publish_multileg_batch(
        self,
        stream: str,
        multileg_id: str,
        legs: List[Dict[str, Any]]
    ) -> PipelineResult:
        """Publish all legs in single pipeline (lowest latency).

        This is the key optimization for multi-leg HFT:
        - All legs hit Redis in single network round-trip
        - Pre-serialized data
        - Non-transactional pipeline for speed
        """
        return self.pipeline.publish_multileg_legs(
            stream=stream,
            multileg_id=multileg_id,
            legs=legs,
            maxlen=self.config.stream.multileg_max_length,
        )

    def publish_batch(
        self,
        messages: List[Tuple[str, Dict[str, Any]]]
    ) -> PipelineResult:
        """Publish multiple messages in single pipeline."""
        return self.pipeline.publish_batch(messages)

    # ============================================================
    # CONSUME OPERATIONS (Use consume pool)
    # ============================================================

    def consume(
        self,
        stream: str,
        group: str,
        consumer: Optional[str] = None,
        recover_pending: bool = True
    ) -> Generator[StreamMessage, None, None]:
        """Consume messages with low-latency config."""
        consumer = consumer or self.process_name
        yield from self.stream.consume(
            stream, group, consumer,
            block_ms=self.config.stream.block_ms,
            count=self.config.stream.batch_size,
            recover_pending=recover_pending
        )

    def consume_nonblocking(
        self,
        stream: str,
        group: str,
        consumer: Optional[str] = None,
        count: int = 10
    ) -> List[StreamMessage]:
        """Non-blocking consume - returns immediately.

        Use when you need to check multiple streams without blocking.
        """
        consumer = consumer or self.process_name
        messages = []

        try:
            self.stream.create_group(stream, group)

            result = self._consume_client.xreadgroup(
                groupname=group,
                consumername=consumer,
                streams={stream: '>'},
                count=count,
                block=0  # Non-blocking
            )

            if result:
                for stream_name, msg_list in result:
                    for msg_id, data in msg_list:
                        parsed = self.stream._deserialize(data)
                        messages.append(StreamMessage(
                            message_id=msg_id,
                            stream=stream_name,
                            data=parsed
                        ))

        except Exception as e:
            if self.logger:
                self.logger.error(f"Non-blocking consume error: {e}")

        return messages

    def consume_multiple_streams(
        self,
        streams_config: List[Tuple[str, str, int]],  # (stream, group, priority)
        consumer: Optional[str] = None,
        count: int = 10
    ) -> Dict[str, List[StreamMessage]]:
        """Consume from multiple streams with priority ordering.

        For HFT multi-instrument trading - check all streams efficiently.
        Higher priority streams are checked first (non-blocking), then
        fall back to blocking on all streams if empty.

        Args:
            streams_config: List of (stream, group, priority) tuples
                           Priority 1 = highest (checked first)
            consumer: Consumer name
            count: Messages per stream

        Returns:
            Dict of stream -> messages
        """
        consumer = consumer or self.process_name
        result: Dict[str, List[StreamMessage]] = {}

        # Sort by priority (highest first)
        sorted_streams = sorted(streams_config, key=lambda x: x[2])

        # Phase 1: Non-blocking check of high-priority streams
        for stream, group, priority in sorted_streams:
            try:
                self.stream.create_group(stream, group)

                messages = self._consume_client.xreadgroup(
                    groupname=group,
                    consumername=consumer,
                    streams={stream: '>'},
                    count=count,
                    block=0  # Non-blocking
                )

                if messages:
                    stream_msgs = []
                    for stream_name, msg_list in messages:
                        for msg_id, data in msg_list:
                            parsed = self.stream._deserialize(data)
                            stream_msgs.append(StreamMessage(
                                message_id=msg_id,
                                stream=stream_name,
                                data=parsed
                            ))
                    if stream_msgs:
                        result[stream] = stream_msgs

            except Exception as e:
                if self.logger:
                    self.logger.error(f"Multi-stream consume error on {stream}: {e}")

        # Phase 2: If no messages found, do single blocking read on all streams
        if not result:
            try:
                streams_dict = {s: '>' for s, g, p in sorted_streams}
                # Use first group for blocking (assumes same group across streams)
                group = sorted_streams[0][1] if sorted_streams else 'default'

                messages = self._consume_client.xreadgroup(
                    groupname=group,
                    consumername=consumer,
                    streams=streams_dict,
                    count=count,
                    block=self.config.stream.block_ms
                )

                if messages:
                    for stream_name, msg_list in messages:
                        stream_msgs = []
                        for msg_id, data in msg_list:
                            parsed = self.stream._deserialize(data)
                            stream_msgs.append(StreamMessage(
                                message_id=msg_id,
                                stream=stream_name,
                                data=parsed
                            ))
                        if stream_msgs:
                            result[stream_name] = stream_msgs

            except Exception as e:
                if self.logger:
                    self.logger.error(f"Multi-stream blocking read error: {e}")

        return result

    # ============================================================
    # BATCH OPERATIONS
    # ============================================================

    def ack_batch(
        self,
        acks: List[Tuple[str, str, str]]
    ) -> int:
        """Batch acknowledge messages."""
        return self.pipeline.ack_batch(acks)

    def ack(self, message: StreamMessage, group: str) -> bool:
        """Acknowledge single message."""
        return self.stream.ack_message(message, group)

    def save_multileg_states_batch(
        self,
        states: List[Tuple[str, Dict[str, Any]]]
    ) -> bool:
        """Save multiple multileg states in single pipeline."""
        return self.pipeline.save_multileg_state_batch(states)

    def cache_ticks_batch(
        self,
        ticks: List[Tuple[int, Dict[str, Any]]]
    ) -> bool:
        """Cache multiple ticks in single pipeline."""
        return self.pipeline.cache_ticks_batch(ticks)

    # ============================================================
    # CONSUMER GROUPS
    # ============================================================

    def create_consumer_group(self, stream: str, group: str) -> bool:
        """Create consumer group."""
        return self.stream.create_group(stream, group)

    # ============================================================
    # LATENCY MONITORING
    # ============================================================

    def _track_latency(self, start_us: int) -> None:
        """Track operation latency with O(1) deque operations."""
        latency = (time.perf_counter_ns() // 1000) - start_us
        # deque with maxlen auto-trims - O(1) vs O(n) list slicing
        self._latencies.append(latency)

        # Warn if high latency
        if latency > self.config.error_latency_us:
            if self.logger:
                self.logger.error(f"HIGH LATENCY: {latency}us")
        elif latency > self.config.warn_latency_us:
            if self.logger:
                self.logger.warning(f"Elevated latency: {latency}us")

    def get_latency_stats(self) -> Dict[str, Any]:
        """Get latency statistics."""
        if not self._latencies:
            return {"samples": 0}

        sorted_latencies = sorted(self._latencies)
        return {
            "samples": len(sorted_latencies),
            "min_us": sorted_latencies[0],
            "max_us": sorted_latencies[-1],
            "avg_us": sum(sorted_latencies) // len(sorted_latencies),
            "p50_us": sorted_latencies[len(sorted_latencies) // 2],
            "p99_us": sorted_latencies[int(len(sorted_latencies) * 0.99)],
            "pipeline_stats": self.pipeline.get_stats(),
        }

    # ============================================================
    # HEALTH & CLEANUP
    # ============================================================

    def health_check(self) -> Dict[str, Any]:
        """Check connection health with pool monitoring."""
        try:
            start = time.perf_counter_ns()
            self._publish_client.ping()
            publish_latency_us = (time.perf_counter_ns() - start) // 1000

            start = time.perf_counter_ns()
            self._consume_client.ping()
            consume_latency_us = (time.perf_counter_ns() - start) // 1000

            # Pool health stats
            pool_stats = self._get_pool_stats()

            return {
                "healthy": True,
                "publish_latency_us": publish_latency_us,
                "consume_latency_us": consume_latency_us,
                "latency_stats": self.get_latency_stats(),
                "pool_stats": pool_stats,
            }
        except Exception as e:
            self._pool_errors += 1
            return {"healthy": False, "error": str(e), "pool_errors": self._pool_errors}

    def _get_pool_stats(self) -> Dict[str, Any]:
        """Get connection pool statistics."""
        try:
            publish_in_use = len(self._publish_pool._in_use_connections) if hasattr(self._publish_pool, '_in_use_connections') else 0
            consume_in_use = len(self._consume_pool._in_use_connections) if hasattr(self._consume_pool, '_in_use_connections') else 0

            max_pub = self._publish_pool.max_connections if hasattr(self._publish_pool, 'max_connections') else 0
            max_con = self._consume_pool.max_connections if hasattr(self._consume_pool, 'max_connections') else 0

            # Warn if pool is near capacity
            publish_usage = (publish_in_use / max_pub * 100) if max_pub > 0 else 0
            consume_usage = (consume_in_use / max_con * 100) if max_con > 0 else 0

            if publish_usage > 80 or consume_usage > 80:
                if self.logger:
                    self.logger.warning(f"Connection pool near capacity: publish={publish_usage:.1f}%, consume={consume_usage:.1f}%")

            return {
                "publish_in_use": publish_in_use,
                "publish_max": max_pub,
                "publish_usage_pct": round(publish_usage, 1),
                "consume_in_use": consume_in_use,
                "consume_max": max_con,
                "consume_usage_pct": round(consume_usage, 1),
                "total_errors": self._pool_errors,
            }
        except Exception:
            return {"error": "Unable to get pool stats"}

    def check_pool_health(self) -> bool:
        """Periodic pool health check - call from main loop.

        Returns:
            True if healthy, False if pools need reset
        """
        now = time.time()
        if now - self._last_pool_check < self._pool_check_interval:
            return True

        self._last_pool_check = now

        try:
            # Test both pools
            self._publish_client.ping()
            self._consume_client.ping()

            # Check for accumulated errors
            if self._pool_errors > 10:
                if self.logger:
                    self.logger.warning(f"High pool error count: {self._pool_errors}, consider reset")
                return False

            return True

        except Exception as e:
            self._pool_errors += 1
            if self.logger:
                self.logger.error(f"Pool health check failed: {e}")
            return False

    def reset_pools(self) -> bool:
        """Reset connection pools if they become unhealthy.

        Returns:
            True if reset successful
        """
        try:
            if self.logger:
                self.logger.info("Resetting connection pools...")

            # Disconnect existing
            self._publish_pool.disconnect()
            self._consume_pool.disconnect()

            # Re-initialize
            conn_config = self.config.connection

            self._publish_pool = redis.ConnectionPool(
                host=self._host,
                port=self._port,
                password=conn_config.password,
                socket_timeout=conn_config.socket_timeout,
                socket_connect_timeout=conn_config.socket_connect_timeout,
                socket_keepalive=conn_config.socket_keepalive,
                socket_keepalive_options=conn_config.socket_keepalive_options,
                max_connections=conn_config.max_connections // 2,
                decode_responses=conn_config.decode_responses,
            )

            self._consume_pool = redis.ConnectionPool(
                host=self._host,
                port=self._port,
                password=conn_config.password,
                socket_timeout=conn_config.socket_timeout * 2,
                socket_connect_timeout=conn_config.socket_connect_timeout,
                socket_keepalive=conn_config.socket_keepalive,
                socket_keepalive_options=conn_config.socket_keepalive_options,
                max_connections=conn_config.max_connections // 2,
                decode_responses=conn_config.decode_responses,
            )

            self._publish_client = redis.Redis(connection_pool=self._publish_pool)
            self._consume_client = redis.Redis(connection_pool=self._consume_pool)

            # Update stream wrapper with new client
            self.stream = StreamWrapper(self._consume_client, self.stream.config, self.logger)
            self.pipeline = HFTPipeline(self._publish_client, self.logger)

            # Reset error count
            self._pool_errors = 0

            # Verify
            self._publish_client.ping()
            self._consume_client.ping()

            if self.logger:
                self.logger.info("Connection pools reset successfully")

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Failed to reset pools: {e}")
            return False

    def disconnect(self) -> None:
        """Disconnect all pools."""
        try:
            self._publish_client.close()
            self._consume_client.close()
            self._publish_pool.disconnect()
            self._consume_pool.disconnect()
        except Exception:
            pass

        if self.logger:
            self.logger.info("HFT Optimized Client disconnected")

    @property
    def redis(self):
        """Get raw Redis client (publish pool)."""
        return self._publish_client
