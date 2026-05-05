"""
Execution Monitor
=================
Monitors the Execution Engine for order execution, broker latency, and health.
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


class ExecutionMonitor(BaseProcessMonitor):
    """
    Monitor for Execution Engine Process

    Tracks:
    - Order execution rate
    - Broker API latency
    - Execution success rate
    - Stale orders skipped
    - Orders in EXECUTING state
    """

    # Thresholds
    MAX_FAILURE_RATE = 5.0  # percentage - execution failures are critical
    MAX_BROKER_LATENCY_MS = 100
    MAX_STALE_ORDERS_PCT = 10.0

    def __init__(self, execution_component=None, logger=None):
        super().__init__("ExecutionMonitor", execution_component, logger)
        self._last_processed = 0
        self._last_check_time = datetime.now()

    def collect_metrics(self) -> List[Metric]:
        """Collect execution engine metrics"""
        metrics = []

        try:
            if self.process:
                # Orders processed
                processed = getattr(self.process, 'orders_processed', 0)
                metrics.append(Metric(
                    name="execution_orders_processed",
                    value=float(processed),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'execution'},
                    unit="orders"
                ))

                # Orders executed
                executed = getattr(self.process, 'orders_executed', 0)
                metrics.append(Metric(
                    name="execution_orders_executed",
                    value=float(executed),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'execution'},
                    unit="orders"
                ))

                # Orders failed
                failed = getattr(self.process, 'orders_failed', 0)
                metrics.append(Metric(
                    name="execution_orders_failed",
                    value=float(failed),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'execution'},
                    unit="orders"
                ))

                # Orders recovered
                recovered = getattr(self.process, 'orders_recovered', 0)
                metrics.append(Metric(
                    name="execution_orders_recovered",
                    value=float(recovered),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'execution'},
                    unit="orders"
                ))

                # Stale orders skipped
                stale = getattr(self.process, 'stale_orders_skipped', 0)
                metrics.append(Metric(
                    name="execution_stale_orders_skipped",
                    value=float(stale),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'execution'},
                    unit="orders"
                ))

                # Success rate
                if processed > 0:
                    success_rate = (executed / processed) * 100
                    metrics.append(Metric(
                        name="execution_success_rate",
                        value=success_rate,
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'execution'},
                        unit="percent"
                    ))

                # Failure rate
                total_attempts = executed + failed
                if total_attempts > 0:
                    failure_rate = (failed / total_attempts) * 100
                    metrics.append(Metric(
                        name="execution_failure_rate",
                        value=failure_rate,
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'execution'},
                        unit="percent"
                    ))

                # Stale rate
                if processed > 0:
                    stale_rate = (stale / processed) * 100
                    metrics.append(Metric(
                        name="execution_stale_rate",
                        value=stale_rate,
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'execution'},
                        unit="percent"
                    ))

                # Processing throughput
                now = datetime.now()
                elapsed = (now - self._last_check_time).total_seconds()
                if elapsed > 0:
                    throughput = (processed - self._last_processed) / elapsed
                    metrics.append(Metric(
                        name="execution_throughput",
                        value=throughput,
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'execution'},
                        unit="orders/sec"
                    ))
                    self._last_processed = processed
                    self._last_check_time = now

            self._store_metrics(metrics)

        except Exception as e:
            self._log_error(f"Error collecting metrics: {e}")

        return metrics

    def health_check(self) -> HealthCheckResult:
        """Perform health check on execution engine"""
        start_time = time.time()
        status = HealthStatus.HEALTHY
        message = "Execution Handler is healthy"
        details = {}

        try:
            if not self.process:
                status = HealthStatus.UNKNOWN
                message = "Execution Handler not registered"
            else:
                # Check health method (includes broker health)
                if hasattr(self.process, 'health_check'):
                    is_healthy = self.process.health_check()
                    if not is_healthy:
                        status = HealthStatus.UNHEALTHY
                        message = "Execution Handler health check failed (Redis or Broker)"

                # Check running status
                is_running = getattr(self.process, '_running', False)
                details['is_running'] = is_running
                if not is_running:
                    status = HealthStatus.UNHEALTHY
                    message = "Execution Handler is not running"

                # Get metrics
                processed = getattr(self.process, 'orders_processed', 0)
                executed = getattr(self.process, 'orders_executed', 0)
                failed = getattr(self.process, 'orders_failed', 0)
                recovered = getattr(self.process, 'orders_recovered', 0)
                stale = getattr(self.process, 'stale_orders_skipped', 0)

                details['orders_processed'] = processed
                details['orders_executed'] = executed
                details['orders_failed'] = failed
                details['orders_recovered'] = recovered
                details['stale_orders_skipped'] = stale

                # Calculate failure rate
                total_attempts = executed + failed
                if total_attempts > 0:
                    failure_rate = (failed / total_attempts) * 100
                    details['failure_rate_pct'] = round(failure_rate, 2)

                    if failure_rate > self.MAX_FAILURE_RATE:
                        status = HealthStatus.DEGRADED
                        message = f"High execution failure rate: {failure_rate:.1f}%"

                # Calculate stale rate
                if processed > 0:
                    stale_rate = (stale / processed) * 100
                    details['stale_rate_pct'] = round(stale_rate, 2)

                    if stale_rate > self.MAX_STALE_ORDERS_PCT:
                        if status == HealthStatus.HEALTHY:
                            status = HealthStatus.DEGRADED
                        message = f"High stale order rate: {stale_rate:.1f}%"

                # Check broker client health separately
                if hasattr(self.process, 'broker_client'):
                    broker = self.process.broker_client
                    if hasattr(broker, 'health_check'):
                        broker_healthy = broker.health_check()
                        details['broker_healthy'] = broker_healthy
                        if not broker_healthy:
                            status = HealthStatus.UNHEALTHY
                            message = "Broker connection unhealthy"

        except Exception as e:
            status = HealthStatus.UNHEALTHY
            message = f"Health check error: {str(e)}"
            self._log_error(message)

        latency_ms = (time.time() - start_time) * 1000
        details['check_latency_ms'] = round(latency_ms, 2)

        result = HealthCheckResult(
            component="Execution",
            status=status,
            message=message,
            latency_ms=latency_ms,
            details=details
        )

        self._last_check = result
        return result

    def get_status(self) -> Dict[str, Any]:
        """Get current execution engine status"""
        status = {
            'name': 'Execution',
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
                'orders_processed': getattr(self.process, 'orders_processed', 0),
                'orders_executed': getattr(self.process, 'orders_executed', 0),
                'orders_failed': getattr(self.process, 'orders_failed', 0),
                'orders_recovered': getattr(self.process, 'orders_recovered', 0),
                'stale_orders_skipped': getattr(self.process, 'stale_orders_skipped', 0),
            }

        return status
