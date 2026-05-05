"""
Market Data Monitor
===================
Monitors the Market Data process for tick throughput, latency, and health.
"""

import time
from datetime import datetime
from typing import Dict, Any, List, Optional

from ..base import (
    BaseProcessMonitor,
    HealthStatus,
    HealthCheckResult,
    Metric,
    MetricType,
)


class MarketDataMonitor(BaseProcessMonitor):
    """
    Monitor for Market Data Process

    Tracks:
    - Tick throughput (ticks/second)
    - Publishing latency
    - WebSocket connection status
    - Stream health
    - Duplicate detection rate
    """

    # Thresholds
    MIN_TICKS_PER_SECOND = 10
    MAX_LATENCY_MS = 50
    MAX_DUPLICATE_RATE = 5.0  # percentage

    def __init__(self, market_data_component=None, logger=None):
        super().__init__("MarketDataMonitor", market_data_component, logger)
        self._last_tick_count = 0
        self._last_check_time = datetime.now()

    def collect_metrics(self) -> List[Metric]:
        """Collect market data metrics"""
        metrics = []

        try:
            if self.process:
                # Get metrics from TickPublisher or similar
                process_metrics = {}
                if hasattr(self.process, 'get_metrics'):
                    process_metrics = self.process.get_metrics()

                # Ticks published
                ticks_published = process_metrics.get('ticks_published', 0)
                metrics.append(Metric(
                    name="market_data_ticks_published",
                    value=float(ticks_published),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'market_data'},
                    unit="ticks"
                ))

                # Calculate throughput
                now = datetime.now()
                elapsed = (now - self._last_check_time).total_seconds()
                if elapsed > 0:
                    tick_diff = ticks_published - self._last_tick_count
                    throughput = tick_diff / elapsed
                    metrics.append(Metric(
                        name="market_data_throughput",
                        value=throughput,
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'market_data'},
                        unit="ticks/sec"
                    ))
                    self._last_tick_count = ticks_published
                    self._last_check_time = now

                # Ticks cached
                ticks_cached = process_metrics.get('ticks_cached', 0)
                metrics.append(Metric(
                    name="market_data_ticks_cached",
                    value=float(ticks_cached),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'market_data'},
                    unit="ticks"
                ))

                # Duplicates skipped
                duplicates = process_metrics.get('duplicates_skipped', 0)
                metrics.append(Metric(
                    name="market_data_duplicates_skipped",
                    value=float(duplicates),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'market_data'},
                    unit="ticks"
                ))

                # Duplicate rate
                if ticks_published > 0:
                    dup_rate = (duplicates / (ticks_published + duplicates)) * 100
                    metrics.append(Metric(
                        name="market_data_duplicate_rate",
                        value=dup_rate,
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'market_data'},
                        unit="percent"
                    ))

            self._store_metrics(metrics)

        except Exception as e:
            self._log_error(f"Error collecting metrics: {e}")

        return metrics

    def health_check(self) -> HealthCheckResult:
        """Perform health check on market data process"""
        start_time = time.time()
        status = HealthStatus.HEALTHY
        message = "Market Data process is healthy"
        details = {}

        try:
            if not self.process:
                status = HealthStatus.UNKNOWN
                message = "Market Data process not registered"
            else:
                # Check health method if available
                if hasattr(self.process, 'health_check'):
                    is_healthy = self.process.health_check()
                    if not is_healthy:
                        status = HealthStatus.UNHEALTHY
                        message = "Market Data health check failed"

                # Get metrics for analysis
                metrics = {}
                if hasattr(self.process, 'get_metrics'):
                    metrics = self.process.get_metrics()

                details['ticks_published'] = metrics.get('ticks_published', 0)
                details['ticks_cached'] = metrics.get('ticks_cached', 0)
                details['duplicates_skipped'] = metrics.get('duplicates_skipped', 0)

                # Calculate throughput
                ticks = metrics.get('ticks_published', 0)
                now = datetime.now()
                elapsed = (now - self._last_check_time).total_seconds()
                if elapsed > 0:
                    tick_diff = ticks - self._last_tick_count
                    throughput = tick_diff / elapsed
                    details['throughput_tps'] = round(throughput, 2)

                    # Check throughput threshold
                    if throughput < self.MIN_TICKS_PER_SECOND and tick_diff > 0:
                        status = HealthStatus.DEGRADED
                        message = f"Low tick throughput: {throughput:.1f} tps"

                # Check duplicate rate
                duplicates = metrics.get('duplicates_skipped', 0)
                if ticks > 0:
                    dup_rate = (duplicates / (ticks + duplicates)) * 100
                    details['duplicate_rate_pct'] = round(dup_rate, 2)
                    if dup_rate > self.MAX_DUPLICATE_RATE:
                        status = HealthStatus.DEGRADED
                        message = f"High duplicate rate: {dup_rate:.1f}%"

        except Exception as e:
            status = HealthStatus.UNHEALTHY
            message = f"Health check error: {str(e)}"
            self._log_error(message)

        latency_ms = (time.time() - start_time) * 1000
        details['check_latency_ms'] = round(latency_ms, 2)

        result = HealthCheckResult(
            component="MarketData",
            status=status,
            message=message,
            latency_ms=latency_ms,
            details=details
        )

        self._last_check = result
        return result

    def get_status(self) -> Dict[str, Any]:
        """Get current market data status"""
        status = {
            'name': 'MarketData',
            'status': 'unknown',
            'uptime_seconds': self.get_uptime_seconds(),
            'metrics': {}
        }

        if self._last_check:
            status['status'] = self._last_check.status.value
            status['last_check'] = self._last_check.timestamp.isoformat()
            status['details'] = self._last_check.details

        if self.process and hasattr(self.process, 'get_metrics'):
            status['metrics'] = self.process.get_metrics()

        return status

    def get_instrument_count(self) -> int:
        """Get number of instruments being tracked"""
        if self.process and hasattr(self.process, '_last_tick'):
            return len(self.process._last_tick)
        return 0
