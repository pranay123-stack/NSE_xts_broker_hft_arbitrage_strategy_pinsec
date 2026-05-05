"""
Latency Monitor
===============
Monitors end-to-end latency and tracks latency percentiles.
"""

import time
import statistics
from datetime import datetime
from typing import Dict, Any, List, Optional, Callable
from collections import deque

from ..base import (
    BaseMonitor,
    HealthStatus,
    HealthCheckResult,
    Metric,
    MetricType,
)


class LatencyMonitor(BaseMonitor):
    """
    Monitor for End-to-End Latency

    Tracks:
    - Tick-to-trade latency
    - Signal generation latency
    - Order execution latency
    - Percentiles (p50, p95, p99)
    """

    # Thresholds
    MAX_TICK_TO_SIGNAL_MS = 5
    MAX_SIGNAL_TO_ORDER_MS = 10
    MAX_ORDER_TO_FILL_MS = 100
    MAX_END_TO_END_MS = 200

    def __init__(self, logger=None, window_size: int = 10000):
        super().__init__("LatencyMonitor", logger)
        self._window_size = window_size

        # Latency windows by type
        self._latencies: Dict[str, deque] = {
            'tick_to_signal': deque(maxlen=window_size),
            'signal_to_order': deque(maxlen=window_size),
            'order_to_fill': deque(maxlen=window_size),
            'end_to_end': deque(maxlen=window_size),
        }

        # Timestamps for tracking
        self._timestamps: Dict[str, Dict[str, float]] = {}

    def record_latency(self, latency_type: str, latency_ms: float, correlation_id: str = None) -> None:
        """Record a latency measurement"""
        if latency_type not in self._latencies:
            self._latencies[latency_type] = deque(maxlen=self._window_size)

        self._latencies[latency_type].append({
            'value': latency_ms,
            'timestamp': datetime.now(),
            'correlation_id': correlation_id
        })

    def start_timer(self, stage: str, correlation_id: str) -> None:
        """Start a timer for latency tracking"""
        if correlation_id not in self._timestamps:
            self._timestamps[correlation_id] = {}
        self._timestamps[correlation_id][stage] = time.time() * 1000  # ms

    def end_timer(self, stage: str, correlation_id: str) -> Optional[float]:
        """End a timer and record latency"""
        if correlation_id not in self._timestamps:
            return None

        if stage not in self._timestamps[correlation_id]:
            return None

        start_time = self._timestamps[correlation_id][stage]
        end_time = time.time() * 1000
        latency_ms = end_time - start_time

        self.record_latency(stage, latency_ms, correlation_id)
        return latency_ms

    def record_tick_received(self, tick_id: str) -> None:
        """Record when a tick was received"""
        self.start_timer('tick', tick_id)

    def record_signal_generated(self, tick_id: str, signal_id: str) -> Optional[float]:
        """Record when signal was generated from tick"""
        latency = self.end_timer('tick', tick_id)
        if latency:
            self.record_latency('tick_to_signal', latency, signal_id)
            self.start_timer('signal', signal_id)
        return latency

    def record_order_created(self, signal_id: str, order_id: str) -> Optional[float]:
        """Record when order was created from signal"""
        latency = self.end_timer('signal', signal_id)
        if latency:
            self.record_latency('signal_to_order', latency, order_id)
            self.start_timer('order', order_id)
        return latency

    def record_order_filled(self, order_id: str) -> Optional[float]:
        """Record when order was filled"""
        latency = self.end_timer('order', order_id)
        if latency:
            self.record_latency('order_to_fill', latency, order_id)
        return latency

    def _calculate_percentile(self, data: List[float], percentile: float) -> float:
        """Calculate percentile from data"""
        if not data:
            return 0.0

        sorted_data = sorted(data)
        index = (len(sorted_data) - 1) * percentile / 100
        lower = int(index)
        upper = lower + 1

        if upper >= len(sorted_data):
            return sorted_data[-1]

        weight = index - lower
        return sorted_data[lower] * (1 - weight) + sorted_data[upper] * weight

    def get_latency_stats(self, latency_type: str) -> Dict[str, float]:
        """Get latency statistics for a type"""
        if latency_type not in self._latencies:
            return {}

        values = [item['value'] for item in self._latencies[latency_type]]
        if not values:
            return {}

        return {
            'count': len(values),
            'min': min(values),
            'max': max(values),
            'mean': statistics.mean(values),
            'median': statistics.median(values),
            'p95': self._calculate_percentile(values, 95),
            'p99': self._calculate_percentile(values, 99),
            'stddev': statistics.stdev(values) if len(values) > 1 else 0
        }

    def collect_metrics(self) -> List[Metric]:
        """Collect latency metrics"""
        metrics = []

        try:
            for latency_type, data in self._latencies.items():
                values = [item['value'] for item in data]
                if not values:
                    continue

                # Mean latency
                mean_latency = statistics.mean(values)
                metrics.append(Metric(
                    name=f"latency_{latency_type}_mean_ms",
                    value=mean_latency,
                    metric_type=MetricType.GAUGE,
                    labels={'type': latency_type},
                    unit="ms"
                ))

                # P50 latency
                p50 = self._calculate_percentile(values, 50)
                metrics.append(Metric(
                    name=f"latency_{latency_type}_p50_ms",
                    value=p50,
                    metric_type=MetricType.GAUGE,
                    labels={'type': latency_type},
                    unit="ms"
                ))

                # P95 latency
                p95 = self._calculate_percentile(values, 95)
                metrics.append(Metric(
                    name=f"latency_{latency_type}_p95_ms",
                    value=p95,
                    metric_type=MetricType.GAUGE,
                    labels={'type': latency_type},
                    unit="ms"
                ))

                # P99 latency
                p99 = self._calculate_percentile(values, 99)
                metrics.append(Metric(
                    name=f"latency_{latency_type}_p99_ms",
                    value=p99,
                    metric_type=MetricType.GAUGE,
                    labels={'type': latency_type},
                    unit="ms"
                ))

                # Max latency
                max_latency = max(values)
                metrics.append(Metric(
                    name=f"latency_{latency_type}_max_ms",
                    value=max_latency,
                    metric_type=MetricType.GAUGE,
                    labels={'type': latency_type},
                    unit="ms"
                ))

                # Count
                metrics.append(Metric(
                    name=f"latency_{latency_type}_count",
                    value=float(len(values)),
                    metric_type=MetricType.COUNTER,
                    labels={'type': latency_type},
                    unit="measurements"
                ))

            self._store_metrics(metrics)

        except Exception as e:
            self._log_error(f"Error collecting metrics: {e}")

        return metrics

    def health_check(self) -> HealthCheckResult:
        """Perform health check on latency"""
        start_time = time.time()
        status = HealthStatus.HEALTHY
        message = "Latency is within acceptable limits"
        details = {}

        try:
            # Check each latency type
            thresholds = {
                'tick_to_signal': self.MAX_TICK_TO_SIGNAL_MS,
                'signal_to_order': self.MAX_SIGNAL_TO_ORDER_MS,
                'order_to_fill': self.MAX_ORDER_TO_FILL_MS,
                'end_to_end': self.MAX_END_TO_END_MS,
            }

            latency_status = {}
            for latency_type, threshold in thresholds.items():
                stats = self.get_latency_stats(latency_type)
                latency_status[latency_type] = stats

                if stats:
                    p95 = stats.get('p95', 0)
                    if p95 > threshold:
                        if status == HealthStatus.HEALTHY:
                            status = HealthStatus.DEGRADED
                        message = f"High {latency_type} latency: p95={p95:.1f}ms (threshold: {threshold}ms)"

            details['latencies'] = latency_status

            # Calculate overall end-to-end latency if we have all stages
            tick_to_signal = self.get_latency_stats('tick_to_signal')
            signal_to_order = self.get_latency_stats('signal_to_order')
            order_to_fill = self.get_latency_stats('order_to_fill')

            if all([tick_to_signal, signal_to_order, order_to_fill]):
                estimated_e2e = (
                    tick_to_signal.get('mean', 0) +
                    signal_to_order.get('mean', 0) +
                    order_to_fill.get('mean', 0)
                )
                details['estimated_end_to_end_ms'] = round(estimated_e2e, 2)

                if estimated_e2e > self.MAX_END_TO_END_MS:
                    status = HealthStatus.UNHEALTHY
                    message = f"End-to-end latency too high: {estimated_e2e:.1f}ms"

        except Exception as e:
            status = HealthStatus.UNKNOWN
            message = f"Health check error: {str(e)}"
            self._log_error(message)

        latency_ms = (time.time() - start_time) * 1000
        details['check_latency_ms'] = round(latency_ms, 2)

        result = HealthCheckResult(
            component="Latency",
            status=status,
            message=message,
            latency_ms=latency_ms,
            details=details
        )

        self._last_check = result
        return result

    def get_status(self) -> Dict[str, Any]:
        """Get current latency status"""
        status = {
            'name': 'Latency',
            'status': 'unknown',
            'metrics': {}
        }

        if self._last_check:
            status['status'] = self._last_check.status.value
            status['last_check'] = self._last_check.timestamp.isoformat()
            status['details'] = self._last_check.details

        # Current stats
        for latency_type in self._latencies:
            stats = self.get_latency_stats(latency_type)
            if stats:
                status['metrics'][latency_type] = stats

        return status

    def clear_old_data(self, max_age_seconds: int = 3600) -> int:
        """Clear data older than max_age_seconds"""
        cutoff = datetime.now().timestamp() - max_age_seconds
        cleared = 0

        for latency_type in self._latencies:
            original_len = len(self._latencies[latency_type])
            self._latencies[latency_type] = deque(
                [item for item in self._latencies[latency_type]
                 if item['timestamp'].timestamp() > cutoff],
                maxlen=self._window_size
            )
            cleared += original_len - len(self._latencies[latency_type])

        # Clean up old timestamps
        old_ids = [
            cid for cid, stages in self._timestamps.items()
            if all(ts / 1000 < cutoff for ts in stages.values())
        ]
        for cid in old_ids:
            del self._timestamps[cid]

        return cleared
