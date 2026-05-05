"""
Alert Notifier
==============
Handles alert notifications via various channels.
"""

import json
import time
from datetime import datetime
from typing import Dict, Any, List, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum
from abc import ABC, abstractmethod

from .alert_manager import AlertInstance, AlertState
from ..base import AlertSeverity


class NotificationChannel(Enum):
    """Notification channels"""
    LOG = "log"
    REDIS = "redis"
    WEBHOOK = "webhook"
    EMAIL = "email"
    SLACK = "slack"
    CONSOLE = "console"


@dataclass
class NotificationConfig:
    """Configuration for a notification channel"""
    channel: NotificationChannel
    enabled: bool = True
    min_severity: AlertSeverity = AlertSeverity.INFO
    config: Dict[str, Any] = field(default_factory=dict)


class BaseNotifier(ABC):
    """Base class for notifiers"""

    def __init__(self, config: NotificationConfig, logger=None):
        self.config = config
        self.logger = logger
        self._send_count = 0
        self._last_error: Optional[str] = None

    @abstractmethod
    def send(self, alert: AlertInstance) -> bool:
        """Send notification for an alert"""
        pass

    def should_notify(self, alert: AlertInstance) -> bool:
        """Check if alert should be notified on this channel"""
        if not self.config.enabled:
            return False

        severity_order = [
            AlertSeverity.INFO,
            AlertSeverity.WARNING,
            AlertSeverity.ERROR,
            AlertSeverity.CRITICAL
        ]

        alert_idx = severity_order.index(alert.severity)
        min_idx = severity_order.index(self.config.min_severity)

        return alert_idx >= min_idx

    def get_stats(self) -> Dict[str, Any]:
        """Get notifier statistics"""
        return {
            'channel': self.config.channel.value,
            'enabled': self.config.enabled,
            'send_count': self._send_count,
            'last_error': self._last_error
        }


class ConsoleNotifier(BaseNotifier):
    """Notifier that prints to console"""

    def send(self, alert: AlertInstance) -> bool:
        if not self.should_notify(alert):
            return False

        try:
            severity_colors = {
                AlertSeverity.INFO: '\033[94m',     # Blue
                AlertSeverity.WARNING: '\033[93m',  # Yellow
                AlertSeverity.ERROR: '\033[91m',    # Red
                AlertSeverity.CRITICAL: '\033[95m'  # Magenta
            }
            reset = '\033[0m'

            color = severity_colors.get(alert.severity, '')
            timestamp = alert.triggered_at.strftime('%Y-%m-%d %H:%M:%S')

            print(f"{color}[{alert.severity.value.upper()}]{reset} "
                  f"[{timestamp}] {alert.message} "
                  f"(Rule: {alert.rule_name}, ID: {alert.alert_id})")

            self._send_count += 1
            return True

        except Exception as e:
            self._last_error = str(e)
            return False


class LogNotifier(BaseNotifier):
    """Notifier that logs alerts"""

    def send(self, alert: AlertInstance) -> bool:
        if not self.should_notify(alert):
            return False

        if not self.logger:
            return False

        try:
            log_methods = {
                AlertSeverity.INFO: self.logger.info,
                AlertSeverity.WARNING: self.logger.warning,
                AlertSeverity.ERROR: self.logger.error,
                AlertSeverity.CRITICAL: self.logger.critical
            }

            log_method = log_methods.get(alert.severity, self.logger.warning)
            log_method(f"ALERT [{alert.alert_id}] {alert.rule_name}: {alert.message}")

            self._send_count += 1
            return True

        except Exception as e:
            self._last_error = str(e)
            return False


class RedisNotifier(BaseNotifier):
    """Notifier that publishes to Redis"""

    def __init__(self, config: NotificationConfig, redis_client=None, logger=None):
        super().__init__(config, logger)
        self.redis_client = redis_client
        self.channel = config.config.get('channel', 'xts:alerts')

    def send(self, alert: AlertInstance) -> bool:
        if not self.should_notify(alert):
            return False

        if not self.redis_client:
            self._last_error = "Redis client not configured"
            return False

        try:
            alert_data = {
                'alert_id': alert.alert_id,
                'rule_name': alert.rule_name,
                'severity': alert.severity.value,
                'message': alert.message,
                'state': alert.state.value,
                'triggered_at': alert.triggered_at.isoformat(),
                'tags': alert.tags,
                'details': alert.details
            }

            self.redis_client.publish(self.channel, json.dumps(alert_data))
            self._send_count += 1
            return True

        except Exception as e:
            self._last_error = str(e)
            return False


class WebhookNotifier(BaseNotifier):
    """Notifier that sends to a webhook"""

    def __init__(self, config: NotificationConfig, logger=None):
        super().__init__(config, logger)
        self.url = config.config.get('url')
        self.headers = config.config.get('headers', {'Content-Type': 'application/json'})
        self.timeout = config.config.get('timeout', 5)

    def send(self, alert: AlertInstance) -> bool:
        if not self.should_notify(alert):
            return False

        if not self.url:
            self._last_error = "Webhook URL not configured"
            return False

        try:
            import urllib.request
            import urllib.error

            alert_data = {
                'alert_id': alert.alert_id,
                'rule_name': alert.rule_name,
                'severity': alert.severity.value,
                'message': alert.message,
                'state': alert.state.value,
                'triggered_at': alert.triggered_at.isoformat(),
                'tags': alert.tags,
                'details': alert.details
            }

            data = json.dumps(alert_data).encode('utf-8')
            request = urllib.request.Request(
                self.url,
                data=data,
                headers=self.headers
            )

            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                if response.status == 200:
                    self._send_count += 1
                    return True
                else:
                    self._last_error = f"Webhook returned status {response.status}"
                    return False

        except Exception as e:
            self._last_error = str(e)
            return False


class AlertNotifier:
    """
    Main notifier that manages multiple notification channels

    Features:
    - Multiple notification channels
    - Severity filtering
    - Retry logic
    - Notification history
    """

    def __init__(self, logger=None):
        self.logger = logger
        self._notifiers: Dict[str, BaseNotifier] = {}
        self._notification_history: List[Dict[str, Any]] = []
        self._max_history = 1000

    def add_notifier(self, name: str, notifier: BaseNotifier) -> None:
        """Add a notifier"""
        self._notifiers[name] = notifier

    def remove_notifier(self, name: str) -> bool:
        """Remove a notifier"""
        if name in self._notifiers:
            del self._notifiers[name]
            return True
        return False

    def configure_console(self, min_severity: AlertSeverity = AlertSeverity.WARNING) -> None:
        """Configure console notifier"""
        config = NotificationConfig(
            channel=NotificationChannel.CONSOLE,
            min_severity=min_severity
        )
        self.add_notifier('console', ConsoleNotifier(config))

    def configure_log(self, logger, min_severity: AlertSeverity = AlertSeverity.INFO) -> None:
        """Configure log notifier"""
        config = NotificationConfig(
            channel=NotificationChannel.LOG,
            min_severity=min_severity
        )
        notifier = LogNotifier(config, logger)
        notifier.logger = logger
        self.add_notifier('log', notifier)

    def configure_redis(self,
                        redis_client,
                        channel: str = 'xts:alerts',
                        min_severity: AlertSeverity = AlertSeverity.WARNING) -> None:
        """Configure Redis notifier"""
        config = NotificationConfig(
            channel=NotificationChannel.REDIS,
            min_severity=min_severity,
            config={'channel': channel}
        )
        self.add_notifier('redis', RedisNotifier(config, redis_client, self.logger))

    def configure_webhook(self,
                          url: str,
                          headers: Dict[str, str] = None,
                          min_severity: AlertSeverity = AlertSeverity.ERROR) -> None:
        """Configure webhook notifier"""
        config = NotificationConfig(
            channel=NotificationChannel.WEBHOOK,
            min_severity=min_severity,
            config={
                'url': url,
                'headers': headers or {'Content-Type': 'application/json'}
            }
        )
        self.add_notifier('webhook', WebhookNotifier(config, self.logger))

    def notify(self, alert: AlertInstance) -> Dict[str, bool]:
        """Send notification to all configured channels"""
        results = {}

        for name, notifier in self._notifiers.items():
            try:
                results[name] = notifier.send(alert)
            except Exception as e:
                results[name] = False
                if self.logger:
                    self.logger.error(f"Notifier {name} failed: {e}")

        # Record in history
        self._notification_history.append({
            'alert_id': alert.alert_id,
            'timestamp': datetime.now().isoformat(),
            'results': results
        })

        # Trim history
        if len(self._notification_history) > self._max_history:
            self._notification_history = self._notification_history[-self._max_history:]

        return results

    def get_stats(self) -> Dict[str, Any]:
        """Get notifier statistics"""
        return {
            'notifiers': {name: n.get_stats() for name, n in self._notifiers.items()},
            'notification_count': len(self._notification_history)
        }

    def create_handler(self) -> Callable[[AlertInstance], None]:
        """Create a handler function for AlertManager"""
        def handler(alert: AlertInstance):
            self.notify(alert)
        return handler
