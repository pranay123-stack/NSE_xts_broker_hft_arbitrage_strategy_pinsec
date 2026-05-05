"""
Strategy Monitor
================
Monitors the Strategy Engine for signal generation, throughput, and health.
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


class StrategyMonitor(BaseProcessMonitor):
    """
    Monitor for Strategy Engine Process

    Tracks:
    - Signal generation rate
    - Tick processing throughput
    - Strategy latency
    - Message recovery count
    """

    # Thresholds
    MIN_TICKS_PER_SECOND = 100
    MAX_SIGNAL_LATENCY_MS = 10
    MAX_STALE_MESSAGE_RATE = 1.0  # percentage

    def __init__(self, strategy_component=None, logger=None):
        super().__init__("StrategyMonitor", strategy_component, logger)
        self._last_tick_count = 0
        self._last_signal_count = 0
        self._last_check_time = datetime.now()

    def collect_metrics(self) -> List[Metric]:
        """Collect strategy engine metrics"""
        metrics = []

        try:
            if self.process:
                # Ticks processed
                ticks = getattr(self.process, 'ticks_processed', 0)
                metrics.append(Metric(
                    name="strategy_ticks_processed",
                    value=float(ticks),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'strategy'},
                    unit="ticks"
                ))

                # Signals generated
                signals = getattr(self.process, 'signals_generated', 0)
                metrics.append(Metric(
                    name="strategy_signals_generated",
                    value=float(signals),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'strategy'},
                    unit="signals"
                ))

                # Messages recovered
                recovered = getattr(self.process, 'messages_recovered', 0)
                metrics.append(Metric(
                    name="strategy_messages_recovered",
                    value=float(recovered),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'strategy'},
                    unit="messages"
                ))

                # Calculate throughput
                now = datetime.now()
                elapsed = (now - self._last_check_time).total_seconds()
                if elapsed > 0:
                    tick_throughput = (ticks - self._last_tick_count) / elapsed
                    signal_rate = (signals - self._last_signal_count) / elapsed

                    metrics.append(Metric(
                        name="strategy_tick_throughput",
                        value=tick_throughput,
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'strategy'},
                        unit="ticks/sec"
                    ))

                    metrics.append(Metric(
                        name="strategy_signal_rate",
                        value=signal_rate,
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'strategy'},
                        unit="signals/sec"
                    ))

                    self._last_tick_count = ticks
                    self._last_signal_count = signals
                    self._last_check_time = now

                # Signal conversion rate
                if ticks > 0:
                    conversion_rate = (signals / ticks) * 100
                    metrics.append(Metric(
                        name="strategy_signal_conversion_rate",
                        value=conversion_rate,
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'strategy'},
                        unit="percent"
                    ))

            self._store_metrics(metrics)

        except Exception as e:
            self._log_error(f"Error collecting metrics: {e}")

        return metrics

    def health_check(self) -> HealthCheckResult:
        """Perform health check on strategy engine"""
        start_time = time.time()
        status = HealthStatus.HEALTHY
        message = "Strategy Engine is healthy"
        details = {}

        try:
            if not self.process:
                status = HealthStatus.UNKNOWN
                message = "Strategy Engine not registered"
            else:
                # Check health method
                if hasattr(self.process, 'health_check'):
                    is_healthy = self.process.health_check()
                    if not is_healthy:
                        status = HealthStatus.UNHEALTHY
                        message = "Strategy Engine health check failed"

                # Check running status
                is_running = getattr(self.process, '_running', False)
                details['is_running'] = is_running
                if not is_running:
                    status = HealthStatus.UNHEALTHY
                    message = "Strategy Engine is not running"

                # Get metrics
                ticks = getattr(self.process, 'ticks_processed', 0)
                signals = getattr(self.process, 'signals_generated', 0)
                recovered = getattr(self.process, 'messages_recovered', 0)

                details['ticks_processed'] = ticks
                details['signals_generated'] = signals
                details['messages_recovered'] = recovered

                # Calculate throughput
                now = datetime.now()
                elapsed = (now - self._last_check_time).total_seconds()
                if elapsed > 0 and ticks > self._last_tick_count:
                    throughput = (ticks - self._last_tick_count) / elapsed
                    details['tick_throughput_tps'] = round(throughput, 2)

                    if throughput < self.MIN_TICKS_PER_SECOND:
                        status = HealthStatus.DEGRADED
                        message = f"Low tick throughput: {throughput:.1f} tps"

                # Signal conversion rate
                if ticks > 0:
                    conversion_rate = (signals / ticks) * 100
                    details['signal_conversion_rate_pct'] = round(conversion_rate, 4)

        except Exception as e:
            status = HealthStatus.UNHEALTHY
            message = f"Health check error: {str(e)}"
            self._log_error(message)

        latency_ms = (time.time() - start_time) * 1000
        details['check_latency_ms'] = round(latency_ms, 2)

        result = HealthCheckResult(
            component="Strategy",
            status=status,
            message=message,
            latency_ms=latency_ms,
            details=details
        )

        self._last_check = result
        return result

    def get_status(self) -> Dict[str, Any]:
        """Get current strategy engine status"""
        status = {
            'name': 'Strategy',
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
                'ticks_processed': getattr(self.process, 'ticks_processed', 0),
                'signals_generated': getattr(self.process, 'signals_generated', 0),
                'messages_recovered': getattr(self.process, 'messages_recovered', 0),
            }

        return status
