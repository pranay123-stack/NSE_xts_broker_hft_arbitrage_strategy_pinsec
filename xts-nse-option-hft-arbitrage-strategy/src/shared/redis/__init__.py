"""
Redis Utilities - Wrapper-Based Architecture
=============================================

Single source of truth for all Redis operations.

Structure:
    wrappers/
    ├── connection_wrapper.py    - Connection lifecycle
    ├── stream_wrapper.py        - Stream publish/consume with crash recovery (XAUTOCLAIM)
    ├── state_wrapper.py         - Position/order/multileg persistence + batch ops
    ├── cache_wrapper.py         - Cache + batch operations
    ├── event_wrapper.py         - Event types + message envelope
    ├── channel_wrapper.py       - Pub/Sub for real-time alerts
    ├── hft_client.py            - Main facade combining all wrappers
    ├── hft_config.py            - HFT optimized configurations
    ├── hft_pipeline.py          - Pipeline batching for low latency
    ├── hft_optimized_client.py  - Ultra-low latency client for multi-leg
    ├── lua_scripts.py           - Atomic Lua scripts for HFT
    └── fast_serializer.py       - MessagePack/binary serialization

Usage:
    # Standard client
    from src.shared.redis import HFTClient

    client = HFTClient(host="localhost", port=6379, process_name="strategy")

    # HFT Optimized client (for multi-leg execution)
    from src.shared.redis import HFTOptimizedClient, HFT_ULTRALOW_LATENCY

    client = HFTOptimizedClient(
        host="localhost",
        config=HFT_ULTRALOW_LATENCY,
        process_name="execution"
    )

    # Batch publish all legs in single round-trip
    result = client.publish_multileg_batch(
        stream="xts:execution_requests",
        multileg_id="ML-123",
        legs=[leg1, leg2, leg3]
    )

    # Lua scripts for atomic operations
    from src.shared.redis import LuaScripts
    scripts = LuaScripts(client.redis)
    scripts.atomic_position_update(instrument_id, qty, price, side)

    # Atomic multileg updates (prevents race conditions)
    scripts.atomic_multileg_update_legs(multileg_id, {'leg1': {'status': 'FILLED'}})
    scripts.atomic_multileg_transition(multileg_id, 'PLACING', 'FILLED')

    # Multi-stream consuming (for multi-instrument HFT)
    streams = [
        ('stream1', 'group1', 1),  # priority 1 = highest
        ('stream2', 'group1', 2),
    ]
    messages = client.consume_multiple_streams(streams)

    # Fast serialization (MessagePack)
    from src.shared.redis import FastSerializer
    serializer = FastSerializer()
    data = serializer.serialize(tick_data)  # 3-5x faster than JSON

Version: 6.2.0 - Added TCP_NODELAY, multi-stream consume, pool health monitoring, batch tick ops
"""

# Main facades
from .wrappers.hft_client import HFTClient
from .wrappers.hft_optimized_client import HFTOptimizedClient

# HFT configurations
from .wrappers.hft_config import (
    HFTConfig,
    HFTStreamConfig,
    HFTConnectionConfig,
    HFT_ULTRALOW_LATENCY,
    HFT_BALANCED,
    HFT_RELIABLE,
)

# Pipeline
from .wrappers.hft_pipeline import HFTPipeline, PipelineResult

# Lua Scripts (atomic operations)
from .wrappers.lua_scripts import LuaScripts

# Fast Serialization
from .wrappers.fast_serializer import (
    FastSerializer,
    SerializerType,
    SerializerConfig,
    get_serializer,
)

# Individual wrappers
from .wrappers.connection_wrapper import ConnectionWrapper, ConnectionConfig
from .wrappers.stream_wrapper import StreamWrapper, StreamMessage, StreamConfig
from .wrappers.state_wrapper import StateWrapper
from .wrappers.cache_wrapper import CacheWrapper
from .wrappers.channel_wrapper import ChannelWrapper, ChannelName
from .wrappers.event_wrapper import (
    EventWrapper,
    EventType,
    StreamName,
    ConsumerGroup,
    Message
)

# Resilient Consumer (crash recovery)
from .wrappers.resilient_consumer import ResilientConsumer, RecoveryConfig

__version__ = "6.3.0"

__all__ = [
    # Main facades
    'HFTClient',
    'HFTOptimizedClient',

    # HFT configs
    'HFTConfig',
    'HFTStreamConfig',
    'HFTConnectionConfig',
    'HFT_ULTRALOW_LATENCY',
    'HFT_BALANCED',
    'HFT_RELIABLE',

    # Pipeline
    'HFTPipeline',
    'PipelineResult',

    # Lua Scripts
    'LuaScripts',

    # Fast Serialization
    'FastSerializer',
    'SerializerType',
    'SerializerConfig',
    'get_serializer',

    # Wrappers
    'ConnectionWrapper',
    'ConnectionConfig',
    'StreamWrapper',
    'StreamMessage',
    'StreamConfig',
    'StateWrapper',
    'CacheWrapper',
    'ChannelWrapper',
    'ChannelName',
    'EventWrapper',

    # Event types
    'EventType',
    'StreamName',
    'ConsumerGroup',
    'Message',

    # Resilient Consumer
    'ResilientConsumer',
    'RecoveryConfig',
]
