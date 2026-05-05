"""
Risk Monitor
============
Monitors the Risk Manager for signal validation, approval rates, and health.
"""

import time
from datetime import datetime
from typing import Dict, Any, List

from ..base import (
    BaseProcessMonitor,
    HealthStatus,
    HealthCheckResult,
    Metric,
    MetricType,
)


class RiskMonitor(BaseProcessMonitor):
    """
    Monitor for Risk Manager Process

    Tracks:
    - Signal processing rate
    - Approval/rejection rates
    - Risk limit utilization
    - Position value
    - Daily P&L
    """

    # Thresholds
    MAX_REJECTION_RATE = 50.0  # percentage - high rejection might indicate issues
    MIN_APPROVAL_RATE = 10.0   # percentage - too low might indicate config issues
    MAX_POSITION_VALUE_PCT = 90.0  # percentage of limit

    def __init__(self, risk_component=None, logger=None):
        super().__init__("RiskMonitor", risk_component, logger)
        self._last_processed = 0
        self._last_check_time = datetime.now()

    def collect_metrics(self) -> List[Metric]:
        """Collect risk manager metrics"""
        metrics = []

        try:
            if self.process:
                # Signals processed
                processed = getattr(self.process, 'signals_processed', 0)
                metrics.append(Metric(
                    name="risk_signals_processed",
                    value=float(processed),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'risk'},
                    unit="signals"
                ))

                # Signals approved
                approved = getattr(self.process, 'signals_approved', 0)
                metrics.append(Metric(
                    name="risk_signals_approved",
                    value=float(approved),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'risk'},
                    unit="signals"
                ))

                # Signals rejected
                rejected = getattr(self.process, 'signals_rejected', 0)
                metrics.append(Metric(
                    name="risk_signals_rejected",
                    value=float(rejected),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'risk'},
                    unit="signals"
                ))

                # Messages recovered
                recovered = getattr(self.process, 'messages_recovered', 0)
                metrics.append(Metric(
                    name="risk_messages_recovered",
                    value=float(recovered),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'risk'},
                    unit="messages"
                ))

                # Approval rate
                if processed > 0:
                    approval_rate = (approved / processed) * 100
                    metrics.append(Metric(
                        name="risk_approval_rate",
                        value=approval_rate,
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'risk'},
                        unit="percent"
                    ))

                    rejection_rate = (rejected / processed) * 100
                    metrics.append(Metric(
                        name="risk_rejection_rate",
                        value=rejection_rate,
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'risk'},
                        unit="percent"
                    ))

                # Processing throughput
                now = datetime.now()
                elapsed = (now - self._last_check_time).total_seconds()
                if elapsed > 0:
                    throughput = (processed - self._last_processed) / elapsed
                    metrics.append(Metric(
                        name="risk_processing_throughput",
                        value=throughput,
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'risk'},
                        unit="signals/sec"
                    ))
                    self._last_processed = processed
                    self._last_check_time = now

            self._store_metrics(metrics)

        except Exception as e:
            self._log_error(f"Error collecting metrics: {e}")

        return metrics

    def health_check(self) -> HealthCheckResult:
        """Perform health check on risk manager"""
        start_time = time.time()
        status = HealthStatus.HEALTHY
        message = "Risk Manager is healthy"
        details = {}

        try:
            if not self.process:
                status = HealthStatus.UNKNOWN
                message = "Risk Manager not registered"
            else:
                # Check health method
                if hasattr(self.process, 'health_check'):
                    is_healthy = self.process.health_check()
                    if not is_healthy:
                        status = HealthStatus.UNHEALTHY
                        message = "Risk Manager health check failed"

                # Check running status
                is_running = getattr(self.process, '_running', False)
                details['is_running'] = is_running
                if not is_running:
                    status = HealthStatus.UNHEALTHY
                    message = "Risk Manager is not running"

                # Get metrics
                processed = getattr(self.process, 'signals_processed', 0)
                approved = getattr(self.process, 'signals_approved', 0)
                rejected = getattr(self.process, 'signals_rejected', 0)
                recovered = getattr(self.process, 'messages_recovered', 0)

                details['signals_processed'] = processed
                details['signals_approved'] = approved
                details['signals_rejected'] = rejected
                details['messages_recovered'] = recovered

                # Calculate rates
                if processed > 0:
                    approval_rate = (approved / processed) * 100
                    rejection_rate = (rejected / processed) * 100
                    details['approval_rate_pct'] = round(approval_rate, 2)
                    details['rejection_rate_pct'] = round(rejection_rate, 2)

                    # Check rejection rate
                    if rejection_rate > self.MAX_REJECTION_RATE:
                        status = HealthStatus.DEGRADED
                        message = f"High rejection rate: {rejection_rate:.1f}%"

                # Get risk state if available
                if hasattr(self.process, 'get_current_state'):
                    risk_state = self.process.get_current_state()
                    details['risk_state'] = risk_state

        except Exception as e:
            status = HealthStatus.UNHEALTHY
            message = f"Health check error: {str(e)}"
            self._log_error(message)

        latency_ms = (time.time() - start_time) * 1000
        details['check_latency_ms'] = round(latency_ms, 2)

        result = HealthCheckResult(
            component="Risk",
            status=status,
            message=message,
            latency_ms=latency_ms,
            details=details
        )

        self._last_check = result
        return result

    def get_status(self) -> Dict[str, Any]:
        """Get current risk manager status"""
        status = {
            'name': 'Risk',
            'status': 'unknown',
            'uptime_seconds': self.get_uptime_seconds(),
            'metrics': {}
        }

        if self._last_check:
            status['status'] = self._last_check.status.value
            status['last_check'] = self._last_check.timestamp.isoformat()
            status['details'] = self._last_check.details

        if self.process:
            status['metrics'] = {
                'signals_processed': getattr(self.process, 'signals_processed', 0),
                'signals_approved': getattr(self.process, 'signals_approved', 0),
                'signals_rejected': getattr(self.process, 'signals_rejected', 0),
                'messages_recovered': getattr(self.process, 'messages_recovered', 0),
            }

        return status
