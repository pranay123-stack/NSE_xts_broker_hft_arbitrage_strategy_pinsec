"""
Monitoring Service
==================
Main facade that orchestrates all monitoring components.
"""

import time
import threading
from datetime import datetime
from typing import Dict, Any, List, Optional, Callable
from concurrent.futures import ThreadPoolExecutor, as_completed

from .base import (
    BaseMonitor,
    HealthStatus,
    HealthCheckResult,
    Metric,
    Alert,
    AlertSeverity,
)

from .process import (
    MarketDataMonitor,
    StrategyMonitor,
    RiskMonitor,
    OMSMonitor,
    ExecutionMonitor,
    PositionMonitor,
)

from .redis import RedisMonitor
from .timescaledb import TimescaleDBMonitor

from .system import (
    SystemMonitor,
    NetworkMonitor,
    LatencyMonitor,
)

from .alert import (
    AlertManager,
    AlertNotifier,
    AlertRule,
)

from .dashboard import (
    DashboardDataProvider,
    DashboardRenderer,
)


class MonitoringService:
    """
    Main Monitoring Service Facade

    Orchestrates all monitoring components:
    - Process monitors
    - Infrastructure monitors (Redis, TimescaleDB)
    - System monitors (CPU, Memory, Network, Latency)
    - Alert management
    - Dashboard data

    Features:
    - Unified health check
    - Centralized metrics collection
    - Background monitoring loop
    - Alert integration
    - Dashboard data provision
    """

    def __init__(self, logger=None, config: Dict[str, Any] = None):
        self.logger = logger
        self.config = config or {}

        # Initialize all monitors
        self._monitors: Dict[str, BaseMonitor] = {}
        self._init_monitors()

        # Alert system
        self.alert_manager = AlertManager(logger)
        self.alert_notifier = AlertNotifier(logger)
        self.alert_manager.add_notification_handler(
            self.alert_notifier.create_handler()
        )

        # Dashboard
        self.dashboard_data = DashboardDataProvider(logger)
        self.dashboard_renderer = DashboardRenderer(self.dashboard_data)

        # Background monitoring
        self._monitoring_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._monitoring_interval = self.config.get('monitoring_interval', 10)

        # Stats
        self._check_count = 0
        self._last_check_time: Optional[datetime] = None
        self._startup_time = datetime.now()

    def _init_monitors(self) -> None:
        """Initialize all monitors"""
        # Process monitors
        self._monitors['market_data'] = MarketDataMonitor(self.logger)
        self._monitors['strategy'] = StrategyMonitor(self.logger)
        self._monitors['risk'] = RiskMonitor(self.logger)
        self._monitors['oms'] = OMSMonitor(self.logger)
        self._monitors['execution'] = ExecutionMonitor(self.logger)
        self._monitors['position'] = PositionMonitor(self.logger)

        # Infrastructure monitors
        self._monitors['redis'] = RedisMonitor(self.logger)
        self._monitors['timescaledb'] = TimescaleDBMonitor(self.logger)

        # System monitors
        self._monitors['system'] = SystemMonitor(self.logger)
        self._monitors['network'] = NetworkMonitor(self.logger)
        self._monitors['latency'] = LatencyMonitor(self.logger)

    def configure_redis(self, redis_client) -> None:
        """Configure Redis client for monitors"""
        if 'redis' in self._monitors:
            self._monitors['redis'].set_client(redis_client)

        # Also configure alert notifier for Redis
        self.alert_notifier.configure_redis(redis_client)

    def configure_timescaledb(self, connection_string: str) -> None:
        """Configure TimescaleDB connection"""
        if 'timescaledb' in self._monitors:
            self._monitors['timescaledb'].set_connection_string(connection_string)

    def add_network_endpoint(self, host: str, port: int, name: str = None) -> None:
        """Add a network endpoint to monitor"""
        if 'network' in self._monitors:
            self._monitors['network'].add_endpoint(host, port, name)

    def get_monitor(self, name: str) -> Optional[BaseMonitor]:
        """Get a specific monitor"""
        return self._monitors.get(name)

    def add_alert_rule(self, rule: AlertRule) -> None:
        """Add an alert rule"""
        self.alert_manager.add_rule(rule)

    def setup_default_alert_rules(self) -> None:
        """Setup default alert rules for common conditions"""
        # CPU alert
        self.add_alert_rule(AlertRule(
            name='high_cpu',
            condition=lambda: self._check_cpu_high(),
            severity=AlertSeverity.WARNING,
            message_template='CPU usage is above 80%',
            cooldown_seconds=300,
            tags=['system', 'cpu']
        ))

        # Memory alert
        self.add_alert_rule(AlertRule(
            name='high_memory',
            condition=lambda: self._check_memory_high(),
            severity=AlertSeverity.WARNING,
            message_template='Memory usage is above 85%',
            cooldown_seconds=300,
            tags=['system', 'memory']
        ))

        # Redis alert
        self.add_alert_rule(AlertRule(
            name='redis_unhealthy',
            condition=lambda: self._check_redis_unhealthy(),
            severity=AlertSeverity.CRITICAL,
            message_template='Redis is unhealthy',
            cooldown_seconds=60,
            tags=['infrastructure', 'redis']
        ))

        # High latency alert
        self.add_alert_rule(AlertRule(
            name='high_latency',
            condition=lambda: self._check_latency_high(),
            severity=AlertSeverity.WARNING,
            message_template='End-to-end latency is above threshold',
            cooldown_seconds=120,
            tags=['latency']
        ))

    def _check_cpu_high(self) -> bool:
        """Check if CPU is high"""
        monitor = self._monitors.get('system')
        if monitor and monitor._last_check:
            details = monitor._last_check.details
            return details.get('cpu_percent', 0) > 80
        return False

    def _check_memory_high(self) -> bool:
        """Check if memory is high"""
        monitor = self._monitors.get('system')
        if monitor and monitor._last_check:
            details = monitor._last_check.details
            return details.get('memory_percent', 0) > 85
        return False

    def _check_redis_unhealthy(self) -> bool:
        """Check if Redis is unhealthy"""
        monitor = self._monitors.get('redis')
        if monitor and monitor._last_check:
            return monitor._last_check.status == HealthStatus.UNHEALTHY
        return False

    def _check_latency_high(self) -> bool:
        """Check if latency is high"""
        monitor = self._monitors.get('latency')
        if monitor and monitor._last_check:
            details = monitor._last_check.details
            latencies = details.get('latencies', {})
            e2e = latencies.get('end_to_end', {})
            return e2e.get('p95', 0) > 200
        return False

    def health_check_all(self, parallel: bool = True) -> Dict[str, HealthCheckResult]:
        """Perform health check on all monitors"""
        results = {}

        if parallel:
            with ThreadPoolExecutor(max_workers=len(self._monitors)) as executor:
                futures = {
                    executor.submit(monitor.health_check): name
                    for name, monitor in self._monitors.items()
                }

                for future in as_completed(futures):
                    name = futures[future]
                    try:
                        result = future.result()
                        results[name] = result

                        # Update dashboard
                        self.dashboard_data.update_component_status(
                            name,
                            result.status,
                            result.message,
                            result.details
                        )

                        # Create alert if unhealthy
                        if result.status in [HealthStatus.UNHEALTHY, HealthStatus.DEGRADED]:
                            self.alert_manager.create_alert_from_health_check(
                                name,
                                result.status,
                                result.message,
                                result.details
                            )

                    except Exception as e:
                        if self.logger:
                            self.logger.error(f"Health check failed for {name}: {e}")
                        results[name] = HealthCheckResult(
                            component=name,
                            status=HealthStatus.UNKNOWN,
                            message=f"Error: {str(e)}",
                            latency_ms=0,
                            details={}
                        )
        else:
            for name, monitor in self._monitors.items():
                try:
                    result = monitor.health_check()
                    results[name] = result

                    self.dashboard_data.update_component_status(
                        name,
                        result.status,
                        result.message,
                        result.details
                    )

                except Exception as e:
                    if self.logger:
                        self.logger.error(f"Health check failed for {name}: {e}")
                    results[name] = HealthCheckResult(
                        component=name,
                        status=HealthStatus.UNKNOWN,
                        message=f"Error: {str(e)}",
                        latency_ms=0,
                        details={}
                    )

        self._check_count += 1
        self._last_check_time = datetime.now()

        # Check alert rules
        self.alert_manager.check_rules()

        return results

    def collect_all_metrics(self) -> Dict[str, List[Metric]]:
        """Collect metrics from all monitors"""
        all_metrics = {}

        for name, monitor in self._monitors.items():
            try:
                metrics = monitor.collect_metrics()
                all_metrics[name] = metrics

                # Record in dashboard
                for metric in metrics:
                    self.dashboard_data.record_metric(
                        metric.name,
                        metric.value,
                        metric.unit or ""
                    )

            except Exception as e:
                if self.logger:
                    self.logger.error(f"Metrics collection failed for {name}: {e}")
                all_metrics[name] = []

        return all_metrics

    def get_overall_status(self) -> Dict[str, Any]:
        """Get overall system status"""
        results = self.health_check_all()

        # Determine overall status
        statuses = [r.status for r in results.values()]

        if HealthStatus.UNHEALTHY in statuses:
            overall = HealthStatus.UNHEALTHY
        elif HealthStatus.DEGRADED in statuses:
            overall = HealthStatus.DEGRADED
        elif HealthStatus.UNKNOWN in statuses:
            overall = HealthStatus.UNKNOWN
        else:
            overall = HealthStatus.HEALTHY

        return {
            'overall_status': overall.value,
            'components': {name: r.status.value for name, r in results.items()},
            'active_alerts': len(self.alert_manager.get_active_alerts()),
            'check_count': self._check_count,
            'last_check': self._last_check_time.isoformat() if self._last_check_time else None,
            'uptime_seconds': (datetime.now() - self._startup_time).total_seconds()
        }

    def start_background_monitoring(self) -> None:
        """Start background monitoring loop"""
        if self._monitoring_thread and self._monitoring_thread.is_alive():
            return

        self._stop_event.clear()
        self._monitoring_thread = threading.Thread(
            target=self._monitoring_loop,
            daemon=True
        )
        self._monitoring_thread.start()

        if self.logger:
            self.logger.info(f"Background monitoring started (interval: {self._monitoring_interval}s)")

    def stop_background_monitoring(self) -> None:
        """Stop background monitoring loop"""
        self._stop_event.set()

        if self._monitoring_thread:
            self._monitoring_thread.join(timeout=5)
            self._monitoring_thread = None

        if self.logger:
            self.logger.info("Background monitoring stopped")

    def _monitoring_loop(self) -> None:
        """Background monitoring loop"""
        while not self._stop_event.is_set():
            try:
                self.health_check_all()
                self.collect_all_metrics()

            except Exception as e:
                if self.logger:
                    self.logger.error(f"Monitoring loop error: {e}")

            self._stop_event.wait(self._monitoring_interval)

    def render_dashboard(self, format: str = 'console') -> str:
        """Render dashboard in specified format"""
        if format == 'json':
            return self.dashboard_renderer.render_json()
        elif format == 'html':
            return self.dashboard_renderer.render_html()
        elif format == 'compact':
            return self.dashboard_renderer.render_compact()
        else:
            return self.dashboard_renderer.render_console()

    def get_stats(self) -> Dict[str, Any]:
        """Get monitoring service statistics"""
        return {
            'monitors_count': len(self._monitors),
            'monitors': list(self._monitors.keys()),
            'check_count': self._check_count,
            'last_check': self._last_check_time.isoformat() if self._last_check_time else None,
            'startup_time': self._startup_time.isoformat(),
            'uptime_seconds': (datetime.now() - self._startup_time).total_seconds(),
            'background_monitoring': self._monitoring_thread is not None and self._monitoring_thread.is_alive(),
            'monitoring_interval': self._monitoring_interval,
            'alerts': self.alert_manager.get_alert_stats(),
            'dashboard': self.dashboard_data.get_system_summary()
        }

    # Latency tracking helpers
    def record_tick_received(self, tick_id: str) -> None:
        """Record tick received for latency tracking"""
        latency_monitor = self._monitors.get('latency')
        if latency_monitor:
            latency_monitor.record_tick_received(tick_id)

    def record_signal_generated(self, tick_id: str, signal_id: str) -> Optional[float]:
        """Record signal generated for latency tracking"""
        latency_monitor = self._monitors.get('latency')
        if latency_monitor:
            return latency_monitor.record_signal_generated(tick_id, signal_id)
        return None

    def record_order_created(self, signal_id: str, order_id: str) -> Optional[float]:
        """Record order created for latency tracking"""
        latency_monitor = self._monitors.get('latency')
        if latency_monitor:
            return latency_monitor.record_order_created(signal_id, order_id)
        return None

    def record_order_filled(self, order_id: str) -> Optional[float]:
        """Record order filled for latency tracking"""
        latency_monitor = self._monitors.get('latency')
        if latency_monitor:
            return latency_monitor.record_order_filled(order_id)
        return None

    def shutdown(self) -> None:
        """Shutdown the monitoring service"""
        self.stop_background_monitoring()
        self.alert_manager.clear_all_alerts()

        if self.logger:
            self.logger.info("Monitoring service shutdown complete")
