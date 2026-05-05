"""
================================================================================
MONITORING MODULE - XTS HFT SYSTEM
================================================================================

Comprehensive health monitoring for the entire XTS HFT trading system.
Monitors infrastructure (Redis, TimescaleDB), all trading components,
system resources, and provides alerting and dashboard capabilities.

STRUCTURE:
    monitoring/
    ├── base.py                 # Base classes and models
    ├── monitoring_service.py   # Main facade
    ├── process/                # Process-specific monitors
    │   ├── market_data_monitor.py
    │   ├── strategy_monitor.py
    │   ├── risk_monitor.py
    │   ├── oms_monitor.py
    │   ├── execution_monitor.py
    │   └── position_monitor.py
    ├── redis/                  # Redis monitoring
    │   └── redis_monitor.py
    ├── timescaledb/            # TimescaleDB monitoring
    │   └── timescaledb_monitor.py
    ├── system/                 # System resource monitoring
    │   ├── system_monitor.py
    │   ├── network_monitor.py
    │   └── latency_monitor.py
    ├── alert/                  # Alert management
    │   ├── alert_manager.py
    │   └── alert_notifier.py
    └── dashboard/              # Dashboard components
        ├── dashboard_data.py
        └── dashboard_renderer.py

USAGE:
    from src.shared.monitoring import MonitoringService

    # Initialize monitoring
    monitoring = MonitoringService(logger=logger)

    # Configure infrastructure
    monitoring.configure_redis(redis_client)
    monitoring.configure_timescaledb(connection_string)

    # Add network endpoints to monitor
    monitoring.add_network_endpoint("broker.xts.in", 443, "XTS Broker")

    # Setup default alert rules
    monitoring.setup_default_alert_rules()

    # Start background monitoring
    monitoring.start_background_monitoring()

    # Get system status
    status = monitoring.get_overall_status()
    print(f"System Status: {status['overall_status']}")

    # Render dashboard
    print(monitoring.render_dashboard(format='console'))

    # Shutdown
    monitoring.shutdown()
================================================================================
"""

# ============================================================================
# BASE CLASSES AND MODELS
# ============================================================================

from .base import (
    # Base classes
    BaseMonitor,
    BaseProcessMonitor,

    # Health
    HealthStatus,
    HealthCheckResult,

    # Metrics
    Metric,
    MetricType,

    # Alerts
    Alert,
    AlertSeverity,
)

# ============================================================================
# MAIN SERVICE FACADE
# ============================================================================

from .monitoring_service import MonitoringService

# ============================================================================
# PROCESS SUPERVISOR
# ============================================================================

from .process_supervisor import ProcessSupervisor, ProcessConfig, run_all_processes

# ============================================================================
# PROCESS MONITORS
# ============================================================================

from .process import (
    MarketDataMonitor,
    StrategyMonitor,
    RiskMonitor,
    OMSMonitor,
    ExecutionMonitor,
    PositionMonitor,
)

# ============================================================================
# INFRASTRUCTURE MONITORS
# ============================================================================

from .redis import RedisMonitor
from .timescaledb import TimescaleDBMonitor

# ============================================================================
# SYSTEM MONITORS
# ============================================================================

from .system import (
    SystemMonitor,
    NetworkMonitor,
    LatencyMonitor,
)

# ============================================================================
# ALERT SYSTEM
# ============================================================================

from .alert import (
    AlertManager,
    AlertRule,
    AlertInstance,
    AlertState,
    AlertNotifier,
    NotificationChannel,
    NotificationConfig,
)

# ============================================================================
# DASHBOARD
# ============================================================================

from .dashboard import (
    DashboardDataProvider,
    DashboardMetric,
    ComponentStatus,
    DashboardRenderer,
)

# ============================================================================
# PUBLIC API EXPORTS
# ============================================================================

__all__ = [
    # Main Service
    'MonitoringService',

    # Process Supervisor
    'ProcessSupervisor',
    'ProcessConfig',
    'run_all_processes',

    # Base Classes
    'BaseMonitor',
    'BaseProcessMonitor',

    # Health Models
    'HealthStatus',
    'HealthCheckResult',

    # Metrics
    'Metric',
    'MetricType',

    # Alert Base
    'Alert',
    'AlertSeverity',

    # Process Monitors
    'MarketDataMonitor',
    'StrategyMonitor',
    'RiskMonitor',
    'OMSMonitor',
    'ExecutionMonitor',
    'PositionMonitor',

    # Infrastructure Monitors
    'RedisMonitor',
    'TimescaleDBMonitor',

    # System Monitors
    'SystemMonitor',
    'NetworkMonitor',
    'LatencyMonitor',

    # Alert System
    'AlertManager',
    'AlertRule',
    'AlertInstance',
    'AlertState',
    'AlertNotifier',
    'NotificationChannel',
    'NotificationConfig',

    # Dashboard
    'DashboardDataProvider',
    'DashboardMetric',
    'ComponentStatus',
    'DashboardRenderer',
]
