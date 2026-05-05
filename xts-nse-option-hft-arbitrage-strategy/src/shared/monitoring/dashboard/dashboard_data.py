"""
Dashboard Data Provider
=======================
Provides aggregated data for dashboard visualization.
"""

import time
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from collections import deque
from dataclasses import dataclass, field

from ..base import HealthStatus, Metric


@dataclass
class DashboardMetric:
    """Metric formatted for dashboard display"""
    name: str
    value: float
    unit: str
    trend: str  # 'up', 'down', 'stable'
    change_percent: float
    status: str  # 'good', 'warning', 'critical'
    timestamp: datetime


@dataclass
class ComponentStatus:
    """Status of a component for dashboard"""
    name: str
    status: HealthStatus
    message: str
    last_check: datetime
    metrics: Dict[str, float]
    uptime_percent: float


class DashboardDataProvider:
    """
    Provides data for dashboard visualization

    Features:
    - Real-time metrics aggregation
    - Trend calculation
    - Status summaries
    - Historical data for charts
    """

    def __init__(self, logger=None, history_size: int = 1000):
        self.logger = logger
        self._history_size = history_size
        self._metrics_history: Dict[str, deque] = {}
        self._component_status: Dict[str, ComponentStatus] = {}
        self._uptime_tracker: Dict[str, List[bool]] = {}
        self._last_update = datetime.now()

    def update_component_status(self, name: str, status: HealthStatus,
                                  message: str, metrics: Dict[str, float] = None) -> None:
        """Update status for a component"""
        # Track uptime
        if name not in self._uptime_tracker:
            self._uptime_tracker[name] = []

        is_healthy = status == HealthStatus.HEALTHY
        self._uptime_tracker[name].append(is_healthy)

        # Keep only last 1000 checks
        if len(self._uptime_tracker[name]) > 1000:
            self._uptime_tracker[name] = self._uptime_tracker[name][-1000:]

        # Calculate uptime percentage
        checks = self._uptime_tracker[name]
        uptime_percent = (sum(checks) / len(checks) * 100) if checks else 100.0

        self._component_status[name] = ComponentStatus(
            name=name,
            status=status,
            message=message,
            last_check=datetime.now(),
            metrics=metrics or {},
            uptime_percent=round(uptime_percent, 2)
        )

        self._last_update = datetime.now()

    def record_metric(self, name: str, value: float, unit: str = "") -> None:
        """Record a metric value"""
        if name not in self._metrics_history:
            self._metrics_history[name] = deque(maxlen=self._history_size)

        self._metrics_history[name].append({
            'value': value,
            'unit': unit,
            'timestamp': datetime.now()
        })

    def get_metric_with_trend(self, name: str) -> Optional[DashboardMetric]:
        """Get a metric with trend information"""
        if name not in self._metrics_history:
            return None

        history = list(self._metrics_history[name])
        if not history:
            return None

        current = history[-1]
        current_value = current['value']

        # Calculate trend from last 10 values
        if len(history) >= 2:
            prev_values = [h['value'] for h in history[-10:-1]] if len(history) > 1 else [current_value]
            avg_prev = sum(prev_values) / len(prev_values)

            if avg_prev > 0:
                change_percent = ((current_value - avg_prev) / avg_prev) * 100
            else:
                change_percent = 0.0

            if change_percent > 5:
                trend = 'up'
            elif change_percent < -5:
                trend = 'down'
            else:
                trend = 'stable'
        else:
            trend = 'stable'
            change_percent = 0.0

        # Determine status based on metric type
        status = 'good'
        if 'error' in name.lower() or 'failure' in name.lower():
            if current_value > 0:
                status = 'warning' if current_value < 10 else 'critical'
        elif 'latency' in name.lower():
            if current_value > 100:
                status = 'critical'
            elif current_value > 50:
                status = 'warning'
        elif 'percent' in name.lower() or 'usage' in name.lower():
            if current_value > 90:
                status = 'critical'
            elif current_value > 75:
                status = 'warning'

        return DashboardMetric(
            name=name,
            value=round(current_value, 2),
            unit=current['unit'],
            trend=trend,
            change_percent=round(change_percent, 2),
            status=status,
            timestamp=current['timestamp']
        )

    def get_all_component_status(self) -> Dict[str, Dict[str, Any]]:
        """Get status of all components"""
        result = {}

        for name, status in self._component_status.items():
            result[name] = {
                'name': status.name,
                'status': status.status.value,
                'message': status.message,
                'last_check': status.last_check.isoformat(),
                'metrics': status.metrics,
                'uptime_percent': status.uptime_percent
            }

        return result

    def get_system_summary(self) -> Dict[str, Any]:
        """Get overall system summary"""
        components = list(self._component_status.values())

        if not components:
            return {
                'overall_status': 'unknown',
                'healthy_count': 0,
                'degraded_count': 0,
                'unhealthy_count': 0,
                'total_count': 0,
                'last_update': self._last_update.isoformat()
            }

        status_counts = {
            HealthStatus.HEALTHY: 0,
            HealthStatus.DEGRADED: 0,
            HealthStatus.UNHEALTHY: 0,
            HealthStatus.UNKNOWN: 0
        }

        for component in components:
            status_counts[component.status] += 1

        # Determine overall status
        if status_counts[HealthStatus.UNHEALTHY] > 0:
            overall = 'unhealthy'
        elif status_counts[HealthStatus.DEGRADED] > 0:
            overall = 'degraded'
        elif status_counts[HealthStatus.UNKNOWN] > 0:
            overall = 'unknown'
        else:
            overall = 'healthy'

        # Calculate average uptime
        uptimes = [c.uptime_percent for c in components]
        avg_uptime = sum(uptimes) / len(uptimes) if uptimes else 100.0

        return {
            'overall_status': overall,
            'healthy_count': status_counts[HealthStatus.HEALTHY],
            'degraded_count': status_counts[HealthStatus.DEGRADED],
            'unhealthy_count': status_counts[HealthStatus.UNHEALTHY],
            'unknown_count': status_counts[HealthStatus.UNKNOWN],
            'total_count': len(components),
            'average_uptime': round(avg_uptime, 2),
            'last_update': self._last_update.isoformat()
        }

    def get_metric_history(self, name: str, limit: int = 100) -> List[Dict[str, Any]]:
        """Get historical values for a metric"""
        if name not in self._metrics_history:
            return []

        history = list(self._metrics_history[name])[-limit:]

        return [
            {
                'value': h['value'],
                'unit': h['unit'],
                'timestamp': h['timestamp'].isoformat()
            }
            for h in history
        ]

    def get_chart_data(self, metric_names: List[str],
                       duration_minutes: int = 60) -> Dict[str, List[Dict[str, Any]]]:
        """Get chart data for multiple metrics"""
        cutoff = datetime.now() - timedelta(minutes=duration_minutes)
        result = {}

        for name in metric_names:
            if name not in self._metrics_history:
                result[name] = []
                continue

            history = [
                {
                    'value': h['value'],
                    'timestamp': h['timestamp'].isoformat()
                }
                for h in self._metrics_history[name]
                if h['timestamp'] >= cutoff
            ]

            result[name] = history

        return result

    def get_top_metrics(self, category: str = None, limit: int = 10) -> List[DashboardMetric]:
        """Get top metrics by value"""
        metrics = []

        for name in self._metrics_history:
            if category and category.lower() not in name.lower():
                continue

            metric = self.get_metric_with_trend(name)
            if metric:
                metrics.append(metric)

        return sorted(metrics, key=lambda m: abs(m.value), reverse=True)[:limit]

    def get_alerts_summary(self, active_alerts: List[Any]) -> Dict[str, Any]:
        """Summarize alerts for dashboard"""
        from ..base import AlertSeverity

        by_severity = {
            'critical': 0,
            'error': 0,
            'warning': 0,
            'info': 0
        }

        for alert in active_alerts:
            if hasattr(alert, 'severity'):
                sev = alert.severity.value.lower()
                if sev in by_severity:
                    by_severity[sev] += 1

        return {
            'total_active': len(active_alerts),
            'by_severity': by_severity,
            'has_critical': by_severity['critical'] > 0,
            'has_error': by_severity['error'] > 0
        }

    def export_snapshot(self) -> Dict[str, Any]:
        """Export current dashboard state"""
        return {
            'timestamp': datetime.now().isoformat(),
            'summary': self.get_system_summary(),
            'components': self.get_all_component_status(),
            'metrics': {
                name: self.get_metric_with_trend(name).__dict__
                if self.get_metric_with_trend(name) else None
                for name in list(self._metrics_history.keys())[:50]
            }
        }
