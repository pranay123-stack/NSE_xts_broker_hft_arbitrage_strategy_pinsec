"""
OMS Monitor
===========
Monitors the Order Management System for order creation, multi-leg handling, and health.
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


class OMSMonitor(BaseProcessMonitor):
    """
    Monitor for OMS Handler Process

    Tracks:
    - Order creation rate
    - Multi-leg order status
    - Order failure rate
    - Active orders count
    """

    # Thresholds
    MAX_FAILURE_RATE = 10.0  # percentage
    MAX_ACTIVE_ORDERS = 100

    def __init__(self, oms_component=None, logger=None):
        super().__init__("OMSMonitor", oms_component, logger)
        self._last_processed = 0
        self._last_check_time = datetime.now()

    def collect_metrics(self) -> List[Metric]:
        """Collect OMS metrics"""
        metrics = []

        try:
            if self.process:
                # Signals processed
                processed = getattr(self.process, 'signals_processed', 0)
                metrics.append(Metric(
                    name="oms_signals_processed",
                    value=float(processed),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'oms'},
                    unit="signals"
                ))

                # Orders created
                created = getattr(self.process, 'orders_created', 0)
                metrics.append(Metric(
                    name="oms_orders_created",
                    value=float(created),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'oms'},
                    unit="orders"
                ))

                # Orders failed
                failed = getattr(self.process, 'orders_failed', 0)
                metrics.append(Metric(
                    name="oms_orders_failed",
                    value=float(failed),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'oms'},
                    unit="orders"
                ))

                # Messages recovered
                recovered = getattr(self.process, 'messages_recovered', 0)
                metrics.append(Metric(
                    name="oms_messages_recovered",
                    value=float(recovered),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'oms'},
                    unit="messages"
                ))

                # Multi-legs recovered
                multilegs_recovered = getattr(self.process, 'multilegs_recovered', 0)
                metrics.append(Metric(
                    name="oms_multilegs_recovered",
                    value=float(multilegs_recovered),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'oms'},
                    unit="multilegs"
                ))

                # Failure rate
                total_orders = created + failed
                if total_orders > 0:
                    failure_rate = (failed / total_orders) * 100
                    metrics.append(Metric(
                        name="oms_failure_rate",
                        value=failure_rate,
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'oms'},
                        unit="percent"
                    ))

                # Active orders count
                if hasattr(self.process, 'get_active_orders_count'):
                    active_orders = self.process.get_active_orders_count()
                    metrics.append(Metric(
                        name="oms_active_orders",
                        value=float(active_orders),
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'oms'},
                        unit="orders"
                    ))

                # Processing throughput
                now = datetime.now()
                elapsed = (now - self._last_check_time).total_seconds()
                if elapsed > 0:
                    throughput = (processed - self._last_processed) / elapsed
                    metrics.append(Metric(
                        name="oms_processing_throughput",
                        value=throughput,
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'oms'},
                        unit="signals/sec"
                    ))
                    self._last_processed = processed
                    self._last_check_time = now

            self._store_metrics(metrics)

        except Exception as e:
            self._log_error(f"Error collecting metrics: {e}")

        return metrics

    def health_check(self) -> HealthCheckResult:
        """Perform health check on OMS"""
        start_time = time.time()
        status = HealthStatus.HEALTHY
        message = "OMS Handler is healthy"
        details = {}

        try:
            if not self.process:
                status = HealthStatus.UNKNOWN
                message = "OMS Handler not registered"
            else:
                # Check health method
                if hasattr(self.process, 'health_check'):
                    is_healthy = self.process.health_check()
                    if not is_healthy:
                        status = HealthStatus.UNHEALTHY
                        message = "OMS Handler health check failed"

                # Check running status
                is_running = getattr(self.process, '_running', False)
                details['is_running'] = is_running
                if not is_running:
                    status = HealthStatus.UNHEALTHY
                    message = "OMS Handler is not running"

                # Get metrics
                processed = getattr(self.process, 'signals_processed', 0)
                created = getattr(self.process, 'orders_created', 0)
                failed = getattr(self.process, 'orders_failed', 0)
                recovered = getattr(self.process, 'messages_recovered', 0)
                multilegs_recovered = getattr(self.process, 'multilegs_recovered', 0)

                details['signals_processed'] = processed
                details['orders_created'] = created
                details['orders_failed'] = failed
                details['messages_recovered'] = recovered
                details['multilegs_recovered'] = multilegs_recovered

                # Calculate failure rate
                total_orders = created + failed
                if total_orders > 0:
                    failure_rate = (failed / total_orders) * 100
                    details['failure_rate_pct'] = round(failure_rate, 2)

                    if failure_rate > self.MAX_FAILURE_RATE:
                        status = HealthStatus.DEGRADED
                        message = f"High order failure rate: {failure_rate:.1f}%"

                # Check active orders
                if hasattr(self.process, 'get_active_orders_count'):
                    active_orders = self.process.get_active_orders_count()
                    details['active_orders'] = active_orders

                    if active_orders > self.MAX_ACTIVE_ORDERS:
                        status = HealthStatus.DEGRADED
                        message = f"High active orders count: {active_orders}"

        except Exception as e:
            status = HealthStatus.UNHEALTHY
            message = f"Health check error: {str(e)}"
            self._log_error(message)

        latency_ms = (time.time() - start_time) * 1000
        details['check_latency_ms'] = round(latency_ms, 2)

        result = HealthCheckResult(
            component="OMS",
            status=status,
            message=message,
            latency_ms=latency_ms,
            details=details
        )

        self._last_check = result
        return result

    def get_status(self) -> Dict[str, Any]:
        """Get current OMS status"""
        status = {
            'name': 'OMS',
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
                'orders_created': getattr(self.process, 'orders_created', 0),
                'orders_failed': getattr(self.process, 'orders_failed', 0),
                'messages_recovered': getattr(self.process, 'messages_recovered', 0),
                'multilegs_recovered': getattr(self.process, 'multilegs_recovered', 0),
            }

        return status
