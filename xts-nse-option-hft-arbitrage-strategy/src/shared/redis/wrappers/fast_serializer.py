"""
Fast Serializer - Optimized serialization for HFT
==================================================

Options:
1. MessagePack - Fast binary format (30-50% faster than JSON)
2. Compressed JSON - For large payloads
3. Raw binary - For numeric-heavy data (ticks)

Benchmark: MessagePack is 3-5x faster than JSON for typical HFT messages.
"""

import json
import struct
import time
from typing import Dict, Any, Optional, Union
from dataclasses import dataclass
from enum import Enum

try:
    import msgpack
    HAS_MSGPACK = True
except ImportError:
    HAS_MSGPACK = False

try:
    import lz4.frame
    HAS_LZ4 = True
except ImportError:
    HAS_LZ4 = False


class SerializerType(Enum):
    """Serialization format types."""
    JSON = "json"
    MSGPACK = "msgpack"
    BINARY_TICK = "binary_tick"
    COMPRESSED = "compressed"


@dataclass
class SerializerConfig:
    """Serializer configuration."""
    default_type: SerializerType = SerializerType.MSGPACK if HAS_MSGPACK else SerializerType.JSON
    compress_threshold: int = 1024  # Compress if payload > 1KB
    enable_compression: bool = HAS_LZ4


class FastSerializer:
    """High-performance serializer for HFT data.

    Features:
    - MessagePack for general data (30-50% faster than JSON)
    - Binary format for ticks (fixed struct, fastest)
    - Optional LZ4 compression for large payloads
    - Automatic format detection on deserialization
    """

    # Binary tick format: timestamp(Q), ltp(d), bid(d), ask(d), volume(Q)
    TICK_STRUCT = struct.Struct('<QdddQ')  # 40 bytes fixed

    # Format markers (first byte)
    MARKER_JSON = b'\x00'
    MARKER_MSGPACK = b'\x01'
    MARKER_BINARY_TICK = b'\x02'
    MARKER_COMPRESSED = b'\x03'

    def __init__(self, config: Optional[SerializerConfig] = None, logger=None):
        self.config = config or SerializerConfig()
        self.logger = logger

        # Stats
        self._serialize_count = 0
        self._serialize_time_ns = 0
        self._deserialize_count = 0
        self._deserialize_time_ns = 0

    # ============================================================
    # SERIALIZATION
    # ============================================================

    def serialize(
        self,
        data: Dict[str, Any],
        format_type: Optional[SerializerType] = None
    ) -> bytes:
        """Serialize data to bytes.

        Args:
            data: Data dict to serialize
            format_type: Override default format

        Returns:
            Serialized bytes with format marker
        """
        start = time.perf_counter_ns()
        format_type = format_type or self.config.default_type

        try:
            if format_type == SerializerType.MSGPACK and HAS_MSGPACK:
                result = self.MARKER_MSGPACK + msgpack.packb(data, use_bin_type=True)

            elif format_type == SerializerType.BINARY_TICK:
                result = self._serialize_tick(data)

            elif format_type == SerializerType.COMPRESSED and HAS_LZ4:
                json_bytes = json.dumps(data).encode('utf-8')
                compressed = lz4.frame.compress(json_bytes)
                result = self.MARKER_COMPRESSED + compressed

            else:
                # Fallback to JSON
                result = self.MARKER_JSON + json.dumps(data).encode('utf-8')

            # Auto-compress large payloads
            if (self.config.enable_compression and
                len(result) > self.config.compress_threshold and
                format_type != SerializerType.COMPRESSED and
                HAS_LZ4):
                compressed = lz4.frame.compress(result[1:])
                if len(compressed) < len(result) - 1:
                    result = self.MARKER_COMPRESSED + result[0:1] + compressed

            return result

        finally:
            self._serialize_count += 1
            self._serialize_time_ns += time.perf_counter_ns() - start

    def deserialize(self, data: bytes) -> Dict[str, Any]:
        """Deserialize bytes to dict.

        Auto-detects format from marker byte.

        Args:
            data: Serialized bytes

        Returns:
            Deserialized dict
        """
        start = time.perf_counter_ns()

        try:
            if not data:
                return {}

            marker = data[0:1]
            payload = data[1:]

            if marker == self.MARKER_COMPRESSED and HAS_LZ4:
                # Decompress and recursively deserialize
                decompressed = lz4.frame.decompress(payload)
                return self.deserialize(decompressed)

            elif marker == self.MARKER_MSGPACK and HAS_MSGPACK:
                return msgpack.unpackb(payload, raw=False)

            elif marker == self.MARKER_BINARY_TICK:
                return self._deserialize_tick(payload)

            elif marker == self.MARKER_JSON:
                return json.loads(payload.decode('utf-8'))

            else:
                # Try JSON as fallback (for backwards compatibility)
                return json.loads(data.decode('utf-8'))

        finally:
            self._deserialize_count += 1
            self._deserialize_time_ns += time.perf_counter_ns() - start

    # ============================================================
    # TICK BINARY FORMAT
    # ============================================================

    def serialize_tick(
        self,
        timestamp: int,
        ltp: float,
        bid: float,
        ask: float,
        volume: int,
        instrument_id: int = 0
    ) -> bytes:
        """Serialize tick to compact binary format (40 bytes)."""
        return self.MARKER_BINARY_TICK + self.TICK_STRUCT.pack(
            timestamp, ltp, bid, ask, volume
        )

    def _serialize_tick(self, data: Dict[str, Any]) -> bytes:
        """Serialize tick dict to binary."""
        return self.serialize_tick(
            timestamp=data.get('timestamp', 0),
            ltp=data.get('ltp', 0.0),
            bid=data.get('bid', 0.0),
            ask=data.get('ask', 0.0),
            volume=data.get('volume', 0),
        )

    def _deserialize_tick(self, data: bytes) -> Dict[str, Any]:
        """Deserialize binary tick."""
        timestamp, ltp, bid, ask, volume = self.TICK_STRUCT.unpack(data[:40])
        return {
            'timestamp': timestamp,
            'ltp': ltp,
            'bid': bid,
            'ask': ask,
            'volume': volume,
        }

    def deserialize_tick_fast(self, data: bytes) -> tuple:
        """Deserialize tick to tuple (fastest, avoids dict creation)."""
        if data[0:1] == self.MARKER_BINARY_TICK:
            return self.TICK_STRUCT.unpack(data[1:41])
        # Fallback
        d = self.deserialize(data)
        return (d.get('timestamp', 0), d.get('ltp', 0), d.get('bid', 0),
                d.get('ask', 0), d.get('volume', 0))

    # ============================================================
    # REDIS-COMPATIBLE METHODS
    # ============================================================

    def serialize_for_redis(self, data: Dict[str, Any]) -> Dict[str, str]:
        """Serialize dict for Redis HSET (string values required).

        For HFT, uses base64-encoded binary for nested objects.
        """
        import base64
        result = {}

        for key, value in data.items():
            if isinstance(value, (dict, list)):
                # Serialize nested as binary, encode as base64
                if HAS_MSGPACK:
                    binary = msgpack.packb(value, use_bin_type=True)
                    result[key] = 'B:' + base64.b64encode(binary).decode('ascii')
                else:
                    result[key] = 'J:' + json.dumps(value)
            elif isinstance(value, bool):
                result[key] = '1' if value else '0'
            elif isinstance(value, (int, float)):
                result[key] = str(value)
            else:
                result[key] = str(value)

        return result

    def deserialize_from_redis(self, data: Dict[str, str]) -> Dict[str, Any]:
        """Deserialize Redis hash to dict."""
        import base64
        result = {}

        for key, value in data.items():
            if key.startswith('_'):
                continue  # Skip metadata

            if value.startswith('B:'):
                # Binary msgpack
                binary = base64.b64decode(value[2:])
                result[key] = msgpack.unpackb(binary, raw=False)
            elif value.startswith('J:'):
                # JSON
                result[key] = json.loads(value[2:])
            else:
                # Try to parse as number
                try:
                    if '.' in value:
                        result[key] = float(value)
                    else:
                        result[key] = int(value)
                except ValueError:
                    result[key] = value

        return result

    # ============================================================
    # STATS
    # ============================================================

    def get_stats(self) -> Dict[str, Any]:
        """Get serialization stats."""
        return {
            'serialize_count': self._serialize_count,
            'serialize_avg_ns': (
                self._serialize_time_ns // self._serialize_count
                if self._serialize_count > 0 else 0
            ),
            'deserialize_count': self._deserialize_count,
            'deserialize_avg_ns': (
                self._deserialize_time_ns // self._deserialize_count
                if self._deserialize_count > 0 else 0
            ),
            'has_msgpack': HAS_MSGPACK,
            'has_lz4': HAS_LZ4,
        }

    def reset_stats(self) -> None:
        """Reset stats counters."""
        self._serialize_count = 0
        self._serialize_time_ns = 0
        self._deserialize_count = 0
        self._deserialize_time_ns = 0


# Singleton for common use
_default_serializer: Optional[FastSerializer] = None


def get_serializer() -> FastSerializer:
    """Get default serializer instance."""
    global _default_serializer
    if _default_serializer is None:
        _default_serializer = FastSerializer()
    return _default_serializer
