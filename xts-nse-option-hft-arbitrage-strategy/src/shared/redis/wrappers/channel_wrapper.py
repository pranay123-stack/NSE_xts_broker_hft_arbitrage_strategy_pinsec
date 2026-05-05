"""
Channel Wrapper - Redis Pub/Sub
================================

Single source of truth for:
- Publish to channels (fire-and-forget)
- Subscribe to channels
- Real-time alerts (kill switch, notifications)

NOTE: Pub/Sub is NOT persistent. Use Streams for critical data.
Use channels only for:
- Kill switch alerts
- Real-time notifications
- Broadcasting (where message loss is acceptable)
"""

import json
import threading
from typing import Dict, Any, Optional, Callable, List
from datetime import datetime

import redis


class ChannelName:
    """Standard channel names"""
    KILL_SWITCH = "channel:kill_switch"
    ALERTS = "channel:alerts"
    NOTIFICATIONS = "channel:notifications"
    ORDER_ACKS = "channel:order_acks"
    SIGNALS = "channel:signals"


class ChannelWrapper:
    """
    Redis Pub/Sub Wrapper

    Handles:
    - Publishing to channels
    - Subscribing to channels
    - Pattern subscriptions
    - Real-time alerts

    WARNING: Pub/Sub is fire-and-forget. Messages are lost if
    no subscriber is listening. Use Streams for critical data.
    """

    def __init__(self, client: redis.Redis, logger=None):
        self.redis = client
        self.logger = logger
        self._pubsub: Optional[redis.client.PubSub] = None
        self._subscriber_thread: Optional[threading.Thread] = None
        self._running = False
        self._handlers: Dict[str, Callable] = {}

    # ============================================================
    # PUBLISH (Fire-and-forget)
    # ============================================================

    def publish(
        self,
        channel: str,
        data: Any,
        add_timestamp: bool = True
    ) -> int:
        """
        Publish message to channel

        Args:
            channel: Channel name
            data: Data to publish (auto-serialized)
            add_timestamp: Add timestamp to message

        Returns:
            Number of subscribers that received the message
        """
        try:
            # Prepare message
            if isinstance(data, dict):
                if add_timestamp:
                    data['_timestamp'] = datetime.now().isoformat()
                message = json.dumps(data)
            elif isinstance(data, (list, tuple)):
                message = json.dumps(data)
            else:
                message = str(data)

            # Publish
            num_subscribers = self.redis.publish(channel, message)

            if self.logger and num_subscribers > 0:
                self.logger.debug(f"Published to {channel}: {num_subscribers} subscribers")

            return num_subscribers

        except Exception as e:
            if self.logger:
                self.logger.error(f"Error publishing to {channel}: {e}")
            return 0

    def publish_alert(
        self,
        alert_type: str,
        message: str,
        data: Optional[Dict[str, Any]] = None,
        channel: str = ChannelName.ALERTS
    ) -> int:
        """
        Publish alert message

        Args:
            alert_type: Type of alert (e.g., 'KILL_SWITCH', 'RISK_BREACH')
            message: Alert message
            data: Additional data
            channel: Target channel

        Returns:
            Number of subscribers
        """
        alert_data = {
            'alert_type': alert_type,
            'message': message,
            'data': data or {},
            'timestamp': datetime.now().isoformat()
        }
        return self.publish(channel, alert_data, add_timestamp=False)

    def publish_kill_switch(
        self,
        reason: str,
        triggered_by: str,
        data: Optional[Dict[str, Any]] = None
    ) -> int:
        """
        Publish kill switch alert

        Args:
            reason: Why kill switch was triggered
            triggered_by: Process that triggered it
            data: Additional context

        Returns:
            Number of subscribers
        """
        return self.publish_alert(
            alert_type='KILL_SWITCH',
            message=reason,
            data={
                'triggered_by': triggered_by,
                **(data or {})
            },
            channel=ChannelName.KILL_SWITCH
        )

    # ============================================================
    # SUBSCRIBE
    # ============================================================

    def subscribe(
        self,
        channel: str,
        handler: Callable[[str, Dict[str, Any]], None]
    ) -> None:
        """
        Subscribe to channel with handler

        Args:
            channel: Channel to subscribe to
            handler: Callback function(channel, data)
        """
        self._handlers[channel] = handler

        if not self._pubsub:
            self._pubsub = self.redis.pubsub()

        self._pubsub.subscribe(**{channel: self._message_handler})

        if self.logger:
            self.logger.info(f"Subscribed to channel: {channel}")

    def subscribe_pattern(
        self,
        pattern: str,
        handler: Callable[[str, Dict[str, Any]], None]
    ) -> None:
        """
        Subscribe to channel pattern (e.g., 'channel:*')

        Args:
            pattern: Channel pattern
            handler: Callback function(channel, data)
        """
        self._handlers[pattern] = handler

        if not self._pubsub:
            self._pubsub = self.redis.pubsub()

        self._pubsub.psubscribe(**{pattern: self._message_handler})

        if self.logger:
            self.logger.info(f"Subscribed to pattern: {pattern}")

    def _message_handler(self, message: Dict[str, Any]) -> None:
        """Internal message handler"""
        if message['type'] not in ('message', 'pmessage'):
            return

        channel = message.get('channel', message.get('pattern', ''))
        raw_data = message.get('data', '')

        # Parse data
        try:
            data = json.loads(raw_data) if isinstance(raw_data, str) else raw_data
        except (json.JSONDecodeError, TypeError):
            data = {'raw': raw_data}

        # Find handler
        handler = self._handlers.get(channel)
        if not handler:
            # Try pattern match
            for pattern, h in self._handlers.items():
                if '*' in pattern:
                    handler = h
                    break

        if handler:
            try:
                handler(channel, data)
            except Exception as e:
                if self.logger:
                    self.logger.error(f"Handler error for {channel}: {e}")

    def start_listening(self, in_thread: bool = True) -> None:
        """
        Start listening for messages

        Args:
            in_thread: Run in background thread (default True)
        """
        if not self._pubsub:
            if self.logger:
                self.logger.warning("No subscriptions to listen to")
            return

        self._running = True

        if in_thread:
            self._subscriber_thread = threading.Thread(
                target=self._listen_loop,
                daemon=True
            )
            self._subscriber_thread.start()
            if self.logger:
                self.logger.info("Started Pub/Sub listener thread")
        else:
            self._listen_loop()

    def _listen_loop(self) -> None:
        """Internal listen loop"""
        while self._running:
            try:
                message = self._pubsub.get_message(timeout=1.0)
                if message:
                    self._message_handler(message)
            except Exception as e:
                if self.logger:
                    self.logger.error(f"Listen loop error: {e}")

    def stop_listening(self) -> None:
        """Stop listening for messages"""
        self._running = False

        if self._pubsub:
            self._pubsub.unsubscribe()
            self._pubsub.punsubscribe()
            self._pubsub.close()
            self._pubsub = None

        if self._subscriber_thread:
            self._subscriber_thread.join(timeout=2.0)
            self._subscriber_thread = None

        self._handlers.clear()

        if self.logger:
            self.logger.info("Stopped Pub/Sub listener")

    def unsubscribe(self, channel: str) -> None:
        """Unsubscribe from specific channel"""
        if self._pubsub:
            if '*' in channel:
                self._pubsub.punsubscribe(channel)
            else:
                self._pubsub.unsubscribe(channel)

        self._handlers.pop(channel, None)

    # ============================================================
    # UTILITY
    # ============================================================

    def get_subscribed_channels(self) -> List[str]:
        """Get list of subscribed channels"""
        return list(self._handlers.keys())

    def is_listening(self) -> bool:
        """Check if actively listening"""
        return self._running and self._subscriber_thread is not None
