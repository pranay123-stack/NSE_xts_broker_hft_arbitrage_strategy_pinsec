"""
Redis Wrappers - Clean, Single Source of Truth
===============================================

Each wrapper handles one responsibility:
- ConnectionWrapper: Connect, disconnect, health check
- StreamWrapper: Publish, consume, ack, crash recovery
- StateWrapper: Position, order, multileg persistence
- CacheWrapper: Cache get/set, batch operations
- EventWrapper: Event types, message serialization
- ChannelWrapper: Pub/Sub publish, subscribe
- ResilientConsumer: Auto-reconnect consumer with crash recovery
"""

from .connection_wrapper import ConnectionWrapper
from .stream_wrapper import StreamWrapper
from .state_wrapper import StateWrapper
from .cache_wrapper import CacheWrapper
from .event_wrapper import EventWrapper, EventType, StreamName, Message
from .channel_wrapper import ChannelWrapper
from .resilient_consumer import ResilientConsumer, RecoveryConfig

__all__ = [
    'ConnectionWrapper',
    'StreamWrapper',
    'StateWrapper',
    'CacheWrapper',
    'EventWrapper',
    'EventType',
    'StreamName',
    'Message',
    'ChannelWrapper',
    'ResilientConsumer',
    'RecoveryConfig',
]
