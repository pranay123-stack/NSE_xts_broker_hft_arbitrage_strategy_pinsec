"""
HFT Client - Main Facade
=========================

Single entry point combining all wrappers:
- ConnectionWrapper: Connection lifecycle
- StreamWrapper: Stream publish/consume with crash recovery
- StateWrapper: Position/order/multileg persistence
- CacheWrapper: Cache + batch operations
- EventWrapper: Event types + message envelope
- ChannelWrapper: Pub/Sub for real-time alerts

Usage:
    from src.shared.redis.wrappers import HFTClient

    client = HFTClient(host="localhost", port=6379, process_name="strategy")

    # Startup with crash recovery
    recovery = client.startup_recovery()

    # Consume messages
    for message in client.consume(stream="xts:ticks", group="strategy_group"):
        process(message.data)
        client.ack(message)

    # Publish
    client.publish(stream="xts:signals", data=signal_data)

    # State
    client.save_position(position_id, position_data)

    # Graceful shutdown
    client.graceful_shutdown()
"""

import time
from typing import Dict, Any, Optional, Generator, Callable, List
from datetime import datetime

from src.shared.error_management import (
    RedisConnectionException,
    RedisStreamException,
    log_exception,
)
from .connection_wrapper import ConnectionWrapper
from .stream_wrapper import StreamWrapper, StreamMessage, StreamConfig
from .state_wrapper import StateWrapper
from .cache_wrapper import CacheWrapper
from .channel_wrapper import ChannelWrapper, ChannelName
from .event_wrapper import EventWrapper, EventType, StreamName, ConsumerGroup, Message


class HFTClient:
    """
    HFT Redis Client - Unified Facade

    Combines all wrappers into single entry point for processes.

    Features:
    - Connection management with auto-reconnect
    - Stream publish/consume with crash recovery
    - State persistence (positions, orders, multilegs)
    - Cache operations with batching
    - Pub/Sub for real-time alerts
    - Graceful shutdown markers
    """

    def __init__(
        self,
        host: str = "localhost",
        port: int = 6379,
        db: int = 0,
        process_name: str = "unknown",
        logger=None,
        # Stream config
        max_stream_length: int = 10000,
        block_ms: int = 100,
        batch_size: int = 10,
        signal_expiry_ms: int = 5000
    ):
        """
        Initialize HFT Client

        Args:
            host: Redis host
            port: Redis port
            db: Redis database
            process_name: Name of this process (for state keys)
            logger: Logger instance
            max_stream_length: Max entries in streams
            block_ms: Block timeout for consuming
            batch_size: Messages per consume batch
            signal_expiry_ms: Message age threshold for stale detection
        """
        self.process_name = process_name
        self.logger = logger
        self.signal_expiry_ms = signal_expiry_ms

        # Initialize connection
        self._connection = ConnectionWrapper(
            host=host,
            port=port,
            db=db,
            logger=logger
        )
        self._connection.connect()

        # Get raw client
        self._client = self._connection.client

        # Initialize wrappers
        stream_config = StreamConfig(
            max_length=max_stream_length,
            block_ms=block_ms,
            batch_size=batch_size
        )

        self.stream = StreamWrapper(self._client, stream_config, logger)
        self.state = StateWrapper(self._client, logger)
        self.cache = CacheWrapper(self._client, logger)
        self.channel = ChannelWrapper(self._client, logger)
        self.event = EventWrapper()

        # Shutdown handlers
        self._shutdown_handlers: list = []

        if self.logger:
            self.logger.info(f"HFTClient initialized for process: {process_name}")

    # ============================================================
    # CONNECTION
    # ============================================================

    @property
    def redis(self):
        """Get raw Redis client (for advanced operations)"""
        return self._client

    def health_check(self) -> bool:
        """Check if Redis connection is healthy"""
        result = self._connection.health_check()
        return result.get('healthy', False)

    def reconnect(self) -> bool:
        """Reconnect to Redis"""
        return self._connection.reconnect()

    # ============================================================
    # STARTUP & SHUTDOWN
    # ============================================================

    def startup_recovery(self) -> Dict[str, Any]:
        """
        Perform startup recovery

        Returns:
            Recovery info dict with crash_detected, pending_recovered
        """
        if self.logger:
            self.logger.info("=" * 60)
            self.logger.info(f"STARTUP RECOVERY: {self.process_name}")
            self.logger.info("=" * 60)

        # Check if last shutdown was graceful
        was_graceful = self.state.was_graceful_shutdown()

        # Clear shutdown marker
        self.state.clear_shutdown_marker()

        # Update heartbeat
        self.state.update_heartbeat(self.process_name)

        recovery_info = {
            'crash_detected': not was_graceful,
            'pending_recovered': 0,
            'process_name': self.process_name,
            'timestamp': datetime.now().isoformat()
        }

        if not was_graceful:
            if self.logger:
                self.logger.warning("CRASH DETECTED - Previous shutdown was not graceful")

            # Check for orders in executing state
            executing = self.state.get_executing_orders()
            if executing:
                if self.logger:
                    self.logger.warning(f"Found {len(executing)} orders in EXECUTING state")
                recovery_info['executing_orders'] = list(executing.keys())

            # Check for active multilegs
            multilegs = self.state.get_active_multileg_ids()
            if multilegs:
                if self.logger:
                    self.logger.warning(f"Found {len(multilegs)} active multi-leg orders")
                recovery_info['active_multilegs'] = multilegs

        else:
            if self.logger:
                self.logger.info("Previous shutdown was graceful")

        return recovery_info

    def graceful_shutdown(self) -> None:
        """Perform graceful shutdown"""
        if self.logger:
            self.logger.info(f"Graceful shutdown: {self.process_name}")

        # Call registered handlers
        for handler in self._shutdown_handlers:
            try:
                handler()
            except Exception as e:
                log_exception(
                    e, self.logger,
                    component=self.process_name,
                    message="Shutdown handler error"
                )

        # Set shutdown marker
        self.state.set_shutdown_marker()

        # Clear heartbeat
        self.state.clear_heartbeat(self.process_name)

        # Stop channel listener
        self.channel.stop_listening()

        # Disconnect
        self._connection.disconnect()

        if self.logger:
            self.logger.info("Graceful shutdown complete")

    def register_shutdown_handler(self, handler: Callable) -> None:
        """Register a handler to be called on shutdown"""
        self._shutdown_handlers.append(handler)

    # ============================================================
    # STREAM OPERATIONS (Delegated to StreamWrapper)
    # ============================================================

    def publish(
        self,
        stream: str,
        data: Dict[str, Any],
        maxlen: Optional[int] = None
    ) -> str:
        """Publish message to stream"""
        return self.stream.publish(stream, data, maxlen)

    def consume(
        self,
        stream: str,
        group: str,
        consumer: Optional[str] = None,
        recover_pending: bool = True
    ) -> Generator[StreamMessage, None, None]:
        """
        Consume messages from stream with crash recovery

        Args:
            stream: Stream name
            group: Consumer group name
            consumer: Consumer name (uses process_name if None)
            recover_pending: Recover PENDING messages first

        Yields:
            StreamMessage objects
        """
        consumer = consumer or self.process_name
        yield from self.stream.consume(stream, group, consumer, recover_pending=recover_pending)

    def ack(self, message: StreamMessage, group: str = None) -> bool:
        """Acknowledge message"""
        # Try to get group from stream config or use default
        group = group or f"{self.process_name}_group"
        return self.stream.ack_message(message, group)

    def create_consumer_group(self, stream: str, group: str) -> bool:
        """Create consumer group"""
        return self.stream.create_group(stream, group)

    # ============================================================
    # STATE OPERATIONS (Delegated to StateWrapper)
    # ============================================================

    def save_position(self, position_id: str, data: Dict[str, Any]) -> bool:
        """Save position state"""
        return self.state.save_position(position_id, data)

    def get_position(self, position_id: str) -> Optional[Dict[str, Any]]:
        """Get position by ID"""
        return self.state.get_position(position_id)

    def get_all_positions(self) -> Dict[str, Dict[str, Any]]:
        """Get all active positions"""
        return self.state.get_all_positions()

    def save_order_state(self, order_id: str, data: Dict[str, Any]) -> bool:
        """Save order state"""
        return self.state.save_order(order_id, data)

    def get_order_state(self, order_id: str) -> Optional[Dict[str, Any]]:
        """Get order state"""
        return self.state.get_order(order_id)

    def mark_order_executing(self, order_id: str, data: Dict[str, Any]) -> bool:
        """Mark order as executing (before broker call)"""
        return self.state.mark_order_executing(order_id, data)

    def clear_order_executing(self, order_id: str) -> bool:
        """Clear executing state (after broker response)"""
        return self.state.clear_order_executing(order_id)

    def save_multileg_state(self, multileg_id: str, data: Dict[str, Any]) -> bool:
        """Save multi-leg order state"""
        return self.state.save_multileg(multileg_id, data)

    def get_multileg_state(self, multileg_id: str) -> Optional[Dict[str, Any]]:
        """Get multi-leg order state"""
        return self.state.get_multileg(multileg_id)

    def get_active_multilegs(self) -> List:
        """Get list of active multi-leg order IDs"""
        return self.state.get_active_multileg_ids()

    def complete_multileg(self, multileg_id: str) -> bool:
        """Mark multi-leg as complete"""
        return self.state.complete_multileg(multileg_id)

    def save_state(self, state: Dict[str, Any]) -> bool:
        """Save process state"""
        return self.state.save_process_state(self.process_name, state)

    def get_state(self) -> Optional[Dict[str, Any]]:
        """Get process state"""
        return self.state.get_process_state(self.process_name)

    # ============================================================
    # CACHE OPERATIONS (Delegated to CacheWrapper)
    # ============================================================

    def cache_get(self, key: str) -> Optional[Any]:
        """Get from cache"""
        return self.cache.get(key)

    def cache_set(self, key: str, value: Any, ttl: int = None) -> bool:
        """Set in cache"""
        return self.cache.set(key, value, ttl)

    def cache_tick(self, instrument_id: int, tick_data: Dict[str, Any]) -> bool:
        """Cache latest tick"""
        return self.cache.cache_tick(instrument_id, tick_data)

    def get_tick(self, instrument_id: int) -> Optional[Dict[str, Any]]:
        """Get cached tick"""
        return self.cache.get_tick(instrument_id)

    # ============================================================
    # CHANNEL OPERATIONS (Delegated to ChannelWrapper)
    # ============================================================

    def publish_alert(self, alert_type: str, message: str, data: Dict = None) -> int:
        """Publish alert to channel"""
        return self.channel.publish_alert(alert_type, message, data)

    def publish_kill_switch(self, reason: str, data: Dict = None) -> int:
        """Publish kill switch alert"""
        return self.channel.publish_kill_switch(reason, self.process_name, data)

    def subscribe_alerts(self, handler: Callable) -> None:
        """Subscribe to alerts channel"""
        self.channel.subscribe(ChannelName.ALERTS, handler)

    def subscribe_kill_switch(self, handler: Callable) -> None:
        """Subscribe to kill switch channel"""
        self.channel.subscribe(ChannelName.KILL_SWITCH, handler)

    def start_channel_listener(self) -> None:
        """Start Pub/Sub listener in background"""
        self.channel.start_listening(in_thread=True)

    # ============================================================
    # UTILITY
    # ============================================================

    def update_heartbeat(self) -> bool:
        """Update process heartbeat"""
        return self.state.update_heartbeat(self.process_name)

    def is_message_stale(self, message: StreamMessage) -> bool:
        """Check if message is stale (too old)"""
        return message.age_ms > self.signal_expiry_ms

    def get_metrics(self) -> Dict[str, Any]:
        """Get client metrics"""
        return {
            'process_name': self.process_name,
            'connected': self._connection.is_connected(),
            'cache': self.cache.get_metrics(),
            'health': self._connection.health_check()
        }

    # ============================================================
    # STREAM CLEANUP / MAINTENANCE
    # ============================================================

    def trim_stream(self, stream: str, maxlen: int = None) -> int:
        """Trim stream to max length"""
        return self.stream.trim_stream(stream, maxlen)

    def flush_stream(self, stream: str) -> int:
        """Completely flush/delete a stream"""
        return self.stream.flush_stream(stream)

    def flush_old_messages(self, stream: str, max_age_ms: int) -> int:
        """Delete messages older than specified age"""
        return self.stream.flush_old_messages(stream, max_age_ms)

    def get_stream_info(self, stream: str) -> Dict[str, Any]:
        """Get stream information"""
        return self.stream.get_stream_info(stream)

    def cleanup_idle_consumers(self, stream: str, group: str, max_idle_ms: int = 3600000) -> List:
        """Remove idle consumers from group"""
        return self.stream.cleanup_idle_consumers(stream, group, max_idle_ms)

    def flush_tick_cache(self) -> int:
        """Flush all cached ticks"""
        try:
            keys = self._client.keys("tick:latest:*")
            if keys:
                return self._client.delete(*keys)
            return 0
        except Exception as e:
            if self.logger:
                self.logger.error(f"Error flushing tick cache: {e}")
            return 0

    def flush_all_state(self) -> Dict[str, int]:
        """Flush all process state (positions, orders, etc) - USE WITH CAUTION"""
        result = {}
        try:
            # Positions
            keys = self._client.keys("position:*")
            result['positions'] = self._client.delete(*keys) if keys else 0

            # Orders
            keys = self._client.keys("order:*")
            result['orders'] = self._client.delete(*keys) if keys else 0

            # Executing orders
            keys = self._client.keys("executing:*")
            result['executing'] = self._client.delete(*keys) if keys else 0

            # Multilegs
            keys = self._client.keys("multileg:*")
            result['multilegs'] = self._client.delete(*keys) if keys else 0

            # Process state
            keys = self._client.keys("state:*")
            result['state'] = self._client.delete(*keys) if keys else 0

            if self.logger:
                self.logger.warning(f"Flushed all state: {result}")

            return result
        except Exception as e:
            if self.logger:
                self.logger.error(f"Error flushing state: {e}")
            return result


# Convenience type alias
from typing import List
