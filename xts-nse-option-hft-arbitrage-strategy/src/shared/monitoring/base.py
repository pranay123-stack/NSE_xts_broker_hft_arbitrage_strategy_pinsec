"""
Base Monitor Classes
====================
Abstract base classes for all monitors in the HFT system.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Dict, Any, Optional, List


class HealthStatus(Enum):
    """Health status enumeration"""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


class AlertSeverity(Enum):
    """Alert severity levels"""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class MetricType(Enum):
    """Types of metrics"""
    COUNTER = "counter"
    GAUGE = "gauge"
    HISTOGRAM = "histogram"
    SUMMARY = "summary"


@dataclass
class Metric:
    """Single metric data point"""
    name: str
    value: float
    metric_type: MetricType
    labels: Dict[str, str] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.now)
    unit: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            'name': self.name,
            'value': self.value,
            'type': self.metric_type.value,
            'labels': self.labels,
            'timestamp': self.timestamp.isoformat(),
            'unit': self.unit
        }


@dataclass
class HealthCheckResult:
    """Result of a health check"""
    component: str
    status: HealthStatus
    message: str = ""
    latency_ms: float = 0.0
    details: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.now)

    def is_healthy(self) -> bool:
        return self.status == HealthStatus.HEALTHY

    def is_critical(self) -> bool:
        return self.status == HealthStatus.UNHEALTHY

    def to_dict(self) -> Dict[str, Any]:
        return {
            'component': self.component,
            'status': self.status.value,
            'message': self.message,
            'latency_ms': self.latency_ms,
            'details': self.details,
            'timestamp': self.timestamp.isoformat()
        }


@dataclass
class Alert:
    """Alert data model"""
    alert_id: str
    severity: AlertSeverity
    component: str
    title: str
    message: str
    details: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.now)
    acknowledged: bool = False
    resolved: bool = False
    resolved_at: Optional[datetime] = None

    def is_critical(self) -> bool:
        return self.severity == AlertSeverity.CRITICAL

    def acknowledge(self) -> None:
        self.acknowledged = True

    def resolve(self) -> None:
        self.resolved = True
        self.resolved_at = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        return {
            'alert_id': self.alert_id,
            'severity': self.severity.value,
            'component': self.component,
            'title': self.title,
            'message': self.message,
            'details': self.details,
            'timestamp': self.timestamp.isoformat(),
            'acknowledged': self.acknowledged,
            'resolved': self.resolved,
            'resolved_at': self.resolved_at.isoformat() if self.resolved_at else None
        }


class BaseMonitor(ABC):
    """
    Abstract base class for all monitors

    All monitors must implement:
    - collect_metrics(): Collect current metrics
    - health_check(): Perform health check
    - get_status(): Get current status summary
    """

    def __init__(self, name: str, logger=None):
        self.name = name
        self.logger = logger
        self._last_check: Optional[HealthCheckResult] = None
        self._metrics_history: List[Dict[str, Any]] = []
        self._max_history = 1000

    @abstractmethod
    def collect_metrics(self) -> List[Metric]:
        """Collect current metrics from the monitored component"""
        pass

    @abstractmethod
    def health_check(self) -> HealthCheckResult:
        """Perform a health check on the monitored component"""
        pass

    @abstractmethod
    def get_status(self) -> Dict[str, Any]:
        """Get current status summary"""
        pass

    def get_last_check(self) -> Optional[HealthCheckResult]:
        """Get the last health check result"""
        return self._last_check

    def _store_metrics(self, metrics: List[Metric]) -> None:
        """Store metrics in history"""
        for metric in metrics:
            self._metrics_history.append(metric.to_dict())
            if len(self._metrics_history) > self._max_history:
                self._metrics_history.pop(0)

    def get_metrics_history(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Get recent metrics history"""
        return self._metrics_history[-limit:]

    def _log_info(self, message: str) -> None:
        if self.logger:
            self.logger.info(f"[{self.name}] {message}")

    def _log_warning(self, message: str) -> None:
        if self.logger:
            self.logger.warning(f"[{self.name}] {message}")

    def _log_error(self, message: str) -> None:
        if self.logger:
            self.logger.error(f"[{self.name}] {message}")


class BaseProcessMonitor(BaseMonitor):
    """
    Base class for process-specific monitors

    Extends BaseMonitor with process-specific functionality:
    - Tracks message throughput
    - Tracks processing latency
    - Tracks error rates
    """

    def __init__(self, name: str, process_component, logger=None):
        super().__init__(name, logger)
        self.process = process_component
        self._messages_processed = 0
        self._errors_count = 0
        self._start_time = datetime.now()

    def get_uptime_seconds(self) -> float:
        """Get process uptime in seconds"""
        return (datetime.now() - self._start_time).total_seconds()

    def get_throughput(self) -> float:
        """Get messages per second"""
        uptime = self.get_uptime_seconds()
        if uptime > 0:
            return self._messages_processed / uptime
        return 0.0

    def get_error_rate(self) -> float:
        """Get error rate as percentage"""
        if self._messages_processed > 0:
            return (self._errors_count / self._messages_processed) * 100
        return 0.0
