"""
HFT Pipeline - Ultra-low latency Redis operations
==================================================

Optimizations:
- Pipeline batching (single round-trip for multiple ops)
- Non-blocking publishes
- Batch acknowledgments
- Pre-serialized data
"""

import json
import time
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass
import redis


@dataclass
class PipelineResult:
    """Result of pipelined operations."""
    success: bool
    message_ids: List[str]
    latency_us: int  # Microseconds
    error: str = ""


class HFTPipeline:
    """Ultra-low latency Redis pipeline for HFT operations.

    Key optimizations:
    1. Batch multiple XADD into single pipeline
    2. Pre-serialize data before pipeline
    3. Async-style fire-and-forget for non-critical ops
    4. Batch ACKs
    """

    def __init__(self, client: redis.Redis, logger=None):
        self.redis = client
        self.logger = logger

        # Stats
        self._total_ops = 0
        self._total_latency_us = 0

    def publish_batch(
        self,
        messages: List[Tuple[str, Dict[str, Any]]],
        maxlen: int = 1000
    ) -> PipelineResult:
        """Publish multiple messages in single pipeline.

        Args:
            messages: List of (stream, data) tuples
            maxlen: Max stream length

        Returns:
            PipelineResult with message IDs
        """
        start_us = time.perf_counter_ns() // 1000

        try:
            # Pre-serialize all data
            serialized_messages = []
            for stream, data in messages:
                serialized = self._serialize(data)
                serialized_messages.append((stream, serialized))

            # Execute in pipeline
            pipe = self.redis.pipeline(transaction=False)

            for stream, serialized in serialized_messages:
                pipe.xadd(stream, serialized, maxlen=maxlen, approximate=True)

            results = pipe.execute()

            latency_us = (time.perf_counter_ns() // 1000) - start_us
            self._total_ops += len(messages)
            self._total_latency_us += latency_us

            return PipelineResult(
                success=True,
                message_ids=[str(r) for r in results],
                latency_us=latency_us
            )

        except Exception as e:
            latency_us = (time.perf_counter_ns() // 1000) - start_us
            if self.logger:
                self.logger.error(f"Pipeline publish failed: {e}")
            return PipelineResult(
                success=False,
                message_ids=[],
                latency_us=latency_us,
                error=str(e)
            )

    def publish_multileg_legs(
        self,
        stream: str,
        multileg_id: str,
        legs: List[Dict[str, Any]],
        maxlen: int = 1000
    ) -> PipelineResult:
        """Publish all legs of multi-leg order in single pipeline.

        Optimized for HFT - all legs hit Redis in single round-trip.

        Args:
            stream: Target stream
            multileg_id: Multi-leg order ID
            legs: List of leg dicts
            maxlen: Max stream length

        Returns:
            PipelineResult
        """
        messages = []
        for leg in legs:
            leg_data = {
                "type": "MULTILEG_LEG",
                "multileg_id": multileg_id,
                **leg
            }
            messages.append((stream, leg_data))

        return self.publish_batch(messages, maxlen)

    def ack_batch(
        self,
        acks: List[Tuple[str, str, str]]  # (stream, group, message_id)
    ) -> int:
        """Batch acknowledge multiple messages.

        Args:
            acks: List of (stream, group, message_id) tuples

        Returns:
            Number of successful acks
        """
        if not acks:
            return 0

        try:
            pipe = self.redis.pipeline(transaction=False)

            for stream, group, message_id in acks:
                pipe.xack(stream, group, message_id)

            results = pipe.execute()
            return sum(1 for r in results if r > 0)

        except Exception as e:
            if self.logger:
                self.logger.error(f"Batch ack failed: {e}")
            return 0

    def save_multileg_state_batch(
        self,
        states: List[Tuple[str, Dict[str, Any]]],  # (multileg_id, state_dict)
        ttl_seconds: int = 86400
    ) -> bool:
        """Save multiple multileg states in single pipeline.

        Args:
            states: List of (multileg_id, state_dict) tuples
            ttl_seconds: TTL for state keys

        Returns:
            True if all saved
        """
        try:
            pipe = self.redis.pipeline(transaction=False)

            for multileg_id, state in states:
                key = f"multileg:{multileg_id}"
                pipe.hset(key, mapping=self._flatten_for_hash(state))
                pipe.expire(key, ttl_seconds)

            pipe.execute()
            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Batch state save failed: {e}")
            return False

    def cache_ticks_batch(
        self,
        ticks: List[Tuple[int, Dict[str, Any]]]  # (instrument_id, tick_data)
    ) -> bool:
        """Cache multiple ticks in single pipeline.

        Args:
            ticks: List of (instrument_id, tick_data) tuples

        Returns:
            True if all cached
        """
        try:
            pipe = self.redis.pipeline(transaction=False)

            for instrument_id, tick_data in ticks:
                key = f"tick:latest:{instrument_id}"
                pipe.hset(key, mapping={
                    k: json.dumps(v) if isinstance(v, (dict, list)) else str(v)
                    for k, v in tick_data.items()
                })

            pipe.execute()
            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Batch tick cache failed: {e}")
            return False

    def _serialize(self, data: Dict[str, Any]) -> Dict[str, str]:
        """Pre-serialize data for Redis."""
        serialized = {}
        for key, value in data.items():
            if isinstance(value, (dict, list)):
                serialized[key] = json.dumps(value)
            else:
                serialized[key] = str(value)
        serialized['_ts'] = str(int(time.time() * 1000))
        return serialized

    def _flatten_for_hash(self, data: Dict[str, Any]) -> Dict[str, str]:
        """Flatten dict for HSET."""
        flattened = {}
        for key, value in data.items():
            if isinstance(value, (dict, list)):
                flattened[key] = json.dumps(value)
            else:
                flattened[key] = str(value)
        return flattened

    def get_stats(self) -> Dict[str, Any]:
        """Get pipeline stats."""
        avg_latency = (
            self._total_latency_us / self._total_ops
            if self._total_ops > 0 else 0
        )
        return {
            "total_ops": self._total_ops,
            "total_latency_us": self._total_latency_us,
            "avg_latency_us": round(avg_latency, 2),
        }
