"""
Event Wrapper - Event Types & Message Envelope
===============================================

Single source of truth for:
- Event types (TICK, SIGNAL, ORDER, FILL, etc.)
- Stream names
- Consumer group names
- Message envelope structure
"""

from enum import Enum
from dataclasses import dataclass, field
from typing import Dict, Any, Optional
from datetime import datetime
import json


class EventType(Enum):
    """Event types in the HFT system"""

    # Market Data Events
    TICK_DATA = "tick_data"
    TICK_BATCH = "tick_batch"

    # Strategy Events
    SIGNAL_GENERATED = "signal_generated"
    SIGNAL_APPROVED = "signal_approved"
    SIGNAL_REJECTED = "signal_rejected"

    # Order Events
    ORDER_CREATED = "order_created"
    ORDER_SUBMITTED = "order_submitted"
    ORDER_FILLED = "order_filled"
    ORDER_PARTIALLY_FILLED = "order_partially_filled"
    ORDER_CANCELLED = "order_cancelled"
    ORDER_REJECTED = "order_rejected"
    ORDER_FAILED = "order_failed"

    # Position Events
    POSITION_OPENED = "position_opened"
    POSITION_UPDATED = "position_updated"
    POSITION_CLOSED = "position_closed"

    # Risk Events
    RISK_CHECK_PASSED = "risk_check_passed"
    RISK_CHECK_FAILED = "risk_check_failed"
    KILL_SWITCH_TRIGGERED = "kill_switch_triggered"

    # System Events
    HEARTBEAT = "heartbeat"
    STARTUP = "startup"
    SHUTDOWN = "shutdown"
    ERROR = "error"


class StreamName(Enum):
    """Stream names in the HFT system"""

    # Core data flow streams
    TICKS = "xts:ticks"
    SIGNALS = "xts:signals"
    APPROVED_SIGNALS = "xts:approved_signals"
    REJECTED_SIGNALS = "xts:rejected_signals"
    ORDERS = "xts:orders"
    ORDER_UPDATES = "xts:order_updates"
    FILLS = "xts:fills"
    POSITIONS = "xts:positions"

    # System streams
    DLQ = "xts:dlq"
    ALERTS = "xts:alerts"
    HEARTBEATS = "xts:heartbeats"

    def __str__(self) -> str:
        return self.value


class ConsumerGroup(Enum):
    """Consumer group names"""

    STRATEGY = "strategy_group"
    RISK = "risk_group"
    OMS = "oms_group"
    EXECUTION = "execution_group"
    POSITION = "position_group"

    def __str__(self) -> str:
        return self.value


@dataclass
class Message:
    """
    Message envelope for stream communication

    Wraps data with metadata for:
    - Event type identification
    - Source tracking
    - Timestamp
    - Correlation
    """
    event_type: EventType
    data: Dict[str, Any]
    source: str = ""
    correlation_id: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    message_id: str = ""  # Set after publishing

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for stream publishing"""
        return {
            'event_type': self.event_type.value,
            'data': self.data,
            'source': self.source,
            'correlation_id': self.correlation_id,
            'timestamp': self.timestamp
        }

    def to_redis_dict(self) -> Dict[str, str]:
        """Convert to Redis-compatible dict (all string values)"""
        return {
            'event_type': self.event_type.value,
            'data': json.dumps(self.data),
            'source': self.source,
            'correlation_id': self.correlation_id,
            'timestamp': self.timestamp
        }

    @classmethod
    def from_redis_dict(cls, data: Dict[str, str], message_id: str = "") -> 'Message':
        """Create Message from Redis dict"""
        event_type_str = data.get('event_type', 'error')
        try:
            event_type = EventType(event_type_str)
        except ValueError:
            event_type = EventType.ERROR

        parsed_data = data.get('data', '{}')
        if isinstance(parsed_data, str):
            try:
                parsed_data = json.loads(parsed_data)
            except:
                parsed_data = {'raw': parsed_data}

        return cls(
            event_type=event_type,
            data=parsed_data,
            source=data.get('source', ''),
            correlation_id=data.get('correlation_id', ''),
            timestamp=data.get('timestamp', ''),
            message_id=message_id
        )


class EventWrapper:
    """
    Event utilities wrapper

    Provides:
    - Message creation helpers
    - Event type validation
    - Stream name lookup
    """

    @staticmethod
    def create_tick_event(
        instrument_id: int,
        ltp: float,
        bid: float = 0,
        ask: float = 0,
        volume: int = 0,
        source: str = "market_data"
    ) -> Message:
        """Create tick data event"""
        return Message(
            event_type=EventType.TICK_DATA,
            data={
                'instrument_id': instrument_id,
                'ltp': ltp,
                'bid': bid,
                'ask': ask,
                'volume': volume
            },
            source=source
        )

    @staticmethod
    def create_signal_event(
        signal_id: str,
        signal_type: str,
        data: Dict[str, Any],
        source: str = "strategy"
    ) -> Message:
        """Create signal event"""
        return Message(
            event_type=EventType.SIGNAL_GENERATED,
            data={
                'signal_id': signal_id,
                'signal_type': signal_type,
                **data
            },
            source=source,
            correlation_id=signal_id
        )

    @staticmethod
    def create_order_event(
        order_id: str,
        event_type: EventType,
        data: Dict[str, Any],
        source: str = "oms"
    ) -> Message:
        """Create order event"""
        return Message(
            event_type=event_type,
            data={
                'order_id': order_id,
                **data
            },
            source=source,
            correlation_id=order_id
        )

    @staticmethod
    def create_error_event(
        error: str,
        context: Dict[str, Any],
        source: str = "system"
    ) -> Message:
        """Create error event"""
        return Message(
            event_type=EventType.ERROR,
            data={
                'error': error,
                'context': context
            },
            source=source
        )

    @staticmethod
    def get_stream_for_event(event_type: EventType) -> str:
        """Get appropriate stream for event type"""
        mapping = {
            EventType.TICK_DATA: StreamName.TICKS.value,
            EventType.TICK_BATCH: StreamName.TICKS.value,
            EventType.SIGNAL_GENERATED: StreamName.SIGNALS.value,
            EventType.SIGNAL_APPROVED: StreamName.APPROVED_SIGNALS.value,
            EventType.SIGNAL_REJECTED: StreamName.REJECTED_SIGNALS.value,
            EventType.ORDER_CREATED: StreamName.ORDERS.value,
            EventType.ORDER_SUBMITTED: StreamName.ORDERS.value,
            EventType.ORDER_FILLED: StreamName.ORDER_UPDATES.value,
            EventType.ORDER_PARTIALLY_FILLED: StreamName.ORDER_UPDATES.value,
            EventType.POSITION_OPENED: StreamName.POSITIONS.value,
            EventType.POSITION_UPDATED: StreamName.POSITIONS.value,
            EventType.POSITION_CLOSED: StreamName.POSITIONS.value,
            EventType.KILL_SWITCH_TRIGGERED: StreamName.ALERTS.value,
            EventType.ERROR: StreamName.DLQ.value,
        }
        return mapping.get(event_type, StreamName.DLQ.value)

    @staticmethod
    def get_consumer_group_for_stream(stream: str) -> str:
        """Get consumer group for stream"""
        mapping = {
            StreamName.TICKS.value: ConsumerGroup.STRATEGY.value,
            StreamName.SIGNALS.value: ConsumerGroup.RISK.value,
            StreamName.APPROVED_SIGNALS.value: ConsumerGroup.OMS.value,
            StreamName.ORDERS.value: ConsumerGroup.EXECUTION.value,
            StreamName.ORDER_UPDATES.value: ConsumerGroup.POSITION.value,
        }
        return mapping.get(stream, "default_group")
