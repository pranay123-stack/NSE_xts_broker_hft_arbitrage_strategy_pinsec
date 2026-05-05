"""
Alert Manager
=============
Manages alerts, thresholds, and notifications for the monitoring system.
"""

import time
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Callable
from collections import deque
from enum import Enum
from dataclasses import dataclass, field

from ..base import Alert, AlertSeverity, HealthStatus


class AlertState(Enum):
    """State of an alert"""
    ACTIVE = "active"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    SUPPRESSED = "suppressed"


@dataclass
class AlertRule:
    """Rule for generating alerts"""
    name: str
    condition: Callable[[], bool]
    severity: AlertSeverity
    message_template: str
    cooldown_seconds: int = 60
    auto_resolve: bool = True
    tags: List[str] = field(default_factory=list)
    last_triggered: Optional[datetime] = None
    trigger_count: int = 0


@dataclass
class AlertInstance:
    """Instance of a triggered alert"""
    alert_id: str
    rule_name: str
    severity: AlertSeverity
    message: str
    state: AlertState
    triggered_at: datetime
    acknowledged_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None
    acknowledged_by: Optional[str] = None
    details: Dict[str, Any] = field(default_factory=dict)
    tags: List[str] = field(default_factory=list)


class AlertManager:
    """
    Manages alerts for the HFT monitoring system

    Features:
    - Alert rules with conditions
    - Severity levels
    - Cooldown periods
    - Auto-resolution
    - Alert history
    - Notification callbacks
    """

    def __init__(self, logger=None, history_size: int = 1000):
        self.logger = logger
        self._rules: Dict[str, AlertRule] = {}
        self._active_alerts: Dict[str, AlertInstance] = {}
        self._alert_history: deque = deque(maxlen=history_size)
        self._notification_handlers: List[Callable[[AlertInstance], None]] = []
        self._alert_counter = 0
        self._suppressed_rules: Dict[str, datetime] = {}

    def add_rule(self, rule: AlertRule) -> None:
        """Add an alert rule"""
        self._rules[rule.name] = rule

    def remove_rule(self, rule_name: str) -> bool:
        """Remove an alert rule"""
        if rule_name in self._rules:
            del self._rules[rule_name]
            return True
        return False

    def add_notification_handler(self, handler: Callable[[AlertInstance], None]) -> None:
        """Add a notification handler for alerts"""
        self._notification_handlers.append(handler)

    def suppress_rule(self, rule_name: str, duration_seconds: int) -> bool:
        """Suppress a rule for a duration"""
        if rule_name in self._rules:
            self._suppressed_rules[rule_name] = datetime.now() + timedelta(seconds=duration_seconds)
            return True
        return False

    def unsuppress_rule(self, rule_name: str) -> bool:
        """Unsuppress a rule"""
        if rule_name in self._suppressed_rules:
            del self._suppressed_rules[rule_name]
            return True
        return False

    def _is_rule_suppressed(self, rule_name: str) -> bool:
        """Check if a rule is currently suppressed"""
        if rule_name not in self._suppressed_rules:
            return False

        if datetime.now() > self._suppressed_rules[rule_name]:
            del self._suppressed_rules[rule_name]
            return False

        return True

    def _generate_alert_id(self) -> str:
        """Generate a unique alert ID"""
        self._alert_counter += 1
        return f"ALT-{datetime.now().strftime('%Y%m%d%H%M%S')}-{self._alert_counter:04d}"

    def check_rules(self) -> List[AlertInstance]:
        """Check all rules and trigger alerts as needed"""
        triggered = []

        for rule_name, rule in self._rules.items():
            try:
                # Skip suppressed rules
                if self._is_rule_suppressed(rule_name):
                    continue

                # Check cooldown
                if rule.last_triggered:
                    elapsed = (datetime.now() - rule.last_triggered).total_seconds()
                    if elapsed < rule.cooldown_seconds:
                        continue

                # Evaluate condition
                if rule.condition():
                    alert = self._trigger_alert(rule)
                    if alert:
                        triggered.append(alert)
                elif rule.auto_resolve:
                    self._auto_resolve_alerts(rule_name)

            except Exception as e:
                if self.logger:
                    self.logger.error(f"Error checking rule {rule_name}: {e}")

        return triggered

    def _trigger_alert(self, rule: AlertRule) -> Optional[AlertInstance]:
        """Trigger an alert from a rule"""
        # Check if already active
        for alert in self._active_alerts.values():
            if alert.rule_name == rule.name and alert.state == AlertState.ACTIVE:
                return None

        alert_id = self._generate_alert_id()
        alert = AlertInstance(
            alert_id=alert_id,
            rule_name=rule.name,
            severity=rule.severity,
            message=rule.message_template,
            state=AlertState.ACTIVE,
            triggered_at=datetime.now(),
            tags=rule.tags.copy()
        )

        self._active_alerts[alert_id] = alert
        rule.last_triggered = datetime.now()
        rule.trigger_count += 1

        # Notify handlers
        self._notify_handlers(alert)

        return alert

    def _auto_resolve_alerts(self, rule_name: str) -> None:
        """Auto-resolve alerts for a rule"""
        for alert_id, alert in list(self._active_alerts.items()):
            if alert.rule_name == rule_name and alert.state == AlertState.ACTIVE:
                self.resolve_alert(alert_id, "Auto-resolved: condition no longer met")

    def _notify_handlers(self, alert: AlertInstance) -> None:
        """Notify all handlers of an alert"""
        for handler in self._notification_handlers:
            try:
                handler(alert)
            except Exception as e:
                if self.logger:
                    self.logger.error(f"Error in notification handler: {e}")

    def acknowledge_alert(self, alert_id: str, acknowledged_by: str = "system") -> bool:
        """Acknowledge an alert"""
        if alert_id not in self._active_alerts:
            return False

        alert = self._active_alerts[alert_id]
        if alert.state != AlertState.ACTIVE:
            return False

        alert.state = AlertState.ACKNOWLEDGED
        alert.acknowledged_at = datetime.now()
        alert.acknowledged_by = acknowledged_by

        return True

    def resolve_alert(self, alert_id: str, resolution_note: str = None) -> bool:
        """Resolve an alert"""
        if alert_id not in self._active_alerts:
            return False

        alert = self._active_alerts[alert_id]
        alert.state = AlertState.RESOLVED
        alert.resolved_at = datetime.now()
        if resolution_note:
            alert.details['resolution_note'] = resolution_note

        # Move to history
        self._alert_history.append(alert)
        del self._active_alerts[alert_id]

        return True

    def get_active_alerts(self, severity: AlertSeverity = None) -> List[AlertInstance]:
        """Get all active alerts, optionally filtered by severity"""
        alerts = list(self._active_alerts.values())

        if severity:
            alerts = [a for a in alerts if a.severity == severity]

        return sorted(alerts, key=lambda a: a.triggered_at, reverse=True)

    def get_alert_history(self,
                          limit: int = 100,
                          severity: AlertSeverity = None,
                          since: datetime = None) -> List[AlertInstance]:
        """Get alert history"""
        alerts = list(self._alert_history)

        if severity:
            alerts = [a for a in alerts if a.severity == severity]

        if since:
            alerts = [a for a in alerts if a.triggered_at >= since]

        return sorted(alerts, key=lambda a: a.triggered_at, reverse=True)[:limit]

    def get_alert_stats(self) -> Dict[str, Any]:
        """Get alert statistics"""
        active_by_severity = {}
        for alert in self._active_alerts.values():
            sev = alert.severity.value
            active_by_severity[sev] = active_by_severity.get(sev, 0) + 1

        history_by_severity = {}
        for alert in self._alert_history:
            sev = alert.severity.value
            history_by_severity[sev] = history_by_severity.get(sev, 0) + 1

        rule_stats = {}
        for name, rule in self._rules.items():
            rule_stats[name] = {
                'trigger_count': rule.trigger_count,
                'last_triggered': rule.last_triggered.isoformat() if rule.last_triggered else None,
                'severity': rule.severity.value,
                'suppressed': self._is_rule_suppressed(name)
            }

        return {
            'active_count': len(self._active_alerts),
            'active_by_severity': active_by_severity,
            'history_count': len(self._alert_history),
            'history_by_severity': history_by_severity,
            'rules_count': len(self._rules),
            'rules': rule_stats,
            'suppressed_rules': len(self._suppressed_rules)
        }

    def create_alert_from_health_check(self,
                                        component: str,
                                        status: HealthStatus,
                                        message: str,
                                        details: Dict[str, Any] = None) -> Optional[AlertInstance]:
        """Create an alert based on health check result"""
        if status == HealthStatus.HEALTHY:
            return None

        severity_map = {
            HealthStatus.DEGRADED: AlertSeverity.WARNING,
            HealthStatus.UNHEALTHY: AlertSeverity.CRITICAL,
            HealthStatus.UNKNOWN: AlertSeverity.ERROR
        }

        alert_id = self._generate_alert_id()
        alert = AlertInstance(
            alert_id=alert_id,
            rule_name=f"health_check_{component}",
            severity=severity_map.get(status, AlertSeverity.WARNING),
            message=message,
            state=AlertState.ACTIVE,
            triggered_at=datetime.now(),
            details=details or {},
            tags=['health_check', component.lower()]
        )

        self._active_alerts[alert_id] = alert
        self._notify_handlers(alert)

        return alert

    def clear_all_alerts(self) -> int:
        """Clear all active alerts (move to history)"""
        count = len(self._active_alerts)

        for alert in self._active_alerts.values():
            alert.state = AlertState.RESOLVED
            alert.resolved_at = datetime.now()
            alert.details['resolution_note'] = 'Bulk cleared'
            self._alert_history.append(alert)

        self._active_alerts.clear()
        return count
