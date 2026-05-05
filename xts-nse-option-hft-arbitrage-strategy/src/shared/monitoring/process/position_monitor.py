"""
Position Monitor
================
Monitors the Position Manager for position tracking, P&L, and health.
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


class PositionMonitor(BaseProcessMonitor):
    """
    Monitor for Position Manager Process

    Tracks:
    - Position count
    - Position updates rate
    - Daily P&L
    - Carry-forward positions
    """

    # Thresholds
    MAX_POSITION_COUNT = 50
    MAX_DAILY_LOSS = -100000  # Maximum daily loss before alert

    def __init__(self, position_component=None, logger=None):
        super().__init__("PositionMonitor", position_component, logger)
        self._last_processed = 0
        self._last_check_time = datetime.now()

    def collect_metrics(self) -> List[Metric]:
        """Collect position manager metrics"""
        metrics = []

        try:
            if self.process:
                # Updates processed
                processed = getattr(self.process, 'updates_processed', 0)
                metrics.append(Metric(
                    name="position_updates_processed",
                    value=float(processed),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'position'},
                    unit="updates"
                ))

                # Positions created
                created = getattr(self.process, 'positions_created', 0)
                metrics.append(Metric(
                    name="position_positions_created",
                    value=float(created),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'position'},
                    unit="positions"
                ))

                # Positions updated
                updated = getattr(self.process, 'positions_updated', 0)
                metrics.append(Metric(
                    name="position_positions_updated",
                    value=float(updated),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'position'},
                    unit="positions"
                ))

                # Updates recovered
                recovered = getattr(self.process, 'updates_recovered', 0)
                metrics.append(Metric(
                    name="position_updates_recovered",
                    value=float(recovered),
                    metric_type=MetricType.COUNTER,
                    labels={'process': 'position'},
                    unit="updates"
                ))

                # Active positions count
                if hasattr(self.process, 'get_active_positions'):
                    positions = self.process.get_active_positions()
                    position_count = len(positions) if positions else 0
                    metrics.append(Metric(
                        name="position_active_count",
                        value=float(position_count),
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'position'},
                        unit="positions"
                    ))

                # Daily P&L
                if hasattr(self.process, 'get_daily_pnl'):
                    daily_pnl = self.process.get_daily_pnl()
                    metrics.append(Metric(
                        name="position_daily_pnl",
                        value=float(daily_pnl),
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'position'},
                        unit="currency"
                    ))

                # Processing throughput
                now = datetime.now()
                elapsed = (now - self._last_check_time).total_seconds()
                if elapsed > 0:
                    throughput = (processed - self._last_processed) / elapsed
                    metrics.append(Metric(
                        name="position_throughput",
                        value=throughput,
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'position'},
                        unit="updates/sec"
                    ))
                    self._last_processed = processed
                    self._last_check_time = now

            self._store_metrics(metrics)

        except Exception as e:
            self._log_error(f"Error collecting metrics: {e}")

        return metrics

    def health_check(self) -> HealthCheckResult:
        """Perform health check on position manager"""
        start_time = time.time()
        status = HealthStatus.HEALTHY
        message = "Position Manager is healthy"
        details = {}

        try:
            if not self.process:
                status = HealthStatus.UNKNOWN
                message = "Position Manager not registered"
            else:
                # Check health method
                if hasattr(self.process, 'health_check'):
                    is_healthy = self.process.health_check()
                    if not is_healthy:
                        status = HealthStatus.UNHEALTHY
                        message = "Position Manager health check failed"

                # Check running status
                is_running = getattr(self.process, '_running', False)
                details['is_running'] = is_running
                if not is_running:
                    status = HealthStatus.UNHEALTHY
                    message = "Position Manager is not running"

                # Get metrics
                processed = getattr(self.process, 'updates_processed', 0)
                created = getattr(self.process, 'positions_created', 0)
                updated = getattr(self.process, 'positions_updated', 0)
                recovered = getattr(self.process, 'updates_recovered', 0)

                details['updates_processed'] = processed
                details['positions_created'] = created
                details['positions_updated'] = updated
                details['updates_recovered'] = recovered

                # Active positions
                if hasattr(self.process, 'get_active_positions'):
                    positions = self.process.get_active_positions()
                    position_count = len(positions) if positions else 0
                    details['active_positions'] = position_count

                    if position_count > self.MAX_POSITION_COUNT:
                        status = HealthStatus.DEGRADED
                        message = f"High position count: {position_count}"

                # Daily P&L
                if hasattr(self.process, 'get_daily_pnl'):
                    daily_pnl = self.process.get_daily_pnl()
                    details['daily_pnl'] = round(daily_pnl, 2)

                    if daily_pnl < self.MAX_DAILY_LOSS:
                        status = HealthStatus.UNHEALTHY
                        message = f"Daily loss limit breached: {daily_pnl:.2f}"

        except Exception as e:
            status = HealthStatus.UNHEALTHY
            message = f"Health check error: {str(e)}"
            self._log_error(message)

        latency_ms = (time.time() - start_time) * 1000
        details['check_latency_ms'] = round(latency_ms, 2)

        result = HealthCheckResult(
            component="Position",
            status=status,
            message=message,
            latency_ms=latency_ms,
            details=details
        )

        self._last_check = result
        return result

    def get_status(self) -> Dict[str, Any]:
        """Get current position manager status"""
        status = {
            'name': 'Position',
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
                'updates_processed': getattr(self.process, 'updates_processed', 0),
                'positions_created': getattr(self.process, 'positions_created', 0),
                'positions_updated': getattr(self.process, 'positions_updated', 0),
                'updates_recovered': getattr(self.process, 'updates_recovered', 0),
            }

            if hasattr(self.process, 'get_daily_pnl'):
                status['metrics']['daily_pnl'] = self.process.get_daily_pnl()

            if hasattr(self.process, 'get_active_positions'):
                positions = self.process.get_active_positions()
                status['metrics']['active_positions'] = len(positions) if positions else 0

        return status

    def get_position_summary(self) -> Dict[str, Any]:
        """Get summary of all active positions"""
        summary = {
            'total_positions': 0,
            'total_quantity': 0,
            'total_realized_pnl': 0.0,
            'total_unrealized_pnl': 0.0,
            'positions': []
        }

        if self.process and hasattr(self.process, 'get_active_positions'):
            positions = self.process.get_active_positions()
            if positions:
                summary['total_positions'] = len(positions)
                for pos_id, pos_data in positions.items():
                    summary['total_quantity'] += pos_data.get('quantity', 0)
                    summary['total_realized_pnl'] += pos_data.get('realized_pnl', 0)
                    summary['total_unrealized_pnl'] += pos_data.get('unrealized_pnl', 0)
                    summary['positions'].append({
                        'position_id': pos_id,
                        'quantity': pos_data.get('quantity', 0),
                        'avg_price': pos_data.get('avg_price', 0),
                        'realized_pnl': pos_data.get('realized_pnl', 0),
                        'unrealized_pnl': pos_data.get('unrealized_pnl', 0),
                    })

        return summary
