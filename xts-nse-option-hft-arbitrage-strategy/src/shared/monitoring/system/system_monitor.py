"""
System Monitor
==============
Monitors system resources: CPU, memory, disk, and process info.
"""

import os
import time
from datetime import datetime
from typing import Dict, Any, List, Optional

from ..base import (
    BaseMonitor,
    HealthStatus,
    HealthCheckResult,
    Metric,
    MetricType,
)

try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False


class SystemMonitor(BaseMonitor):
    """
    Monitor for System Resources

    Tracks:
    - CPU usage
    - Memory usage
    - Disk usage
    - Process info
    - System load
    - Open file descriptors
    """

    # Thresholds
    MAX_CPU_PERCENT = 80.0
    MAX_MEMORY_PERCENT = 85.0
    MAX_DISK_PERCENT = 90.0
    MAX_OPEN_FDS_PERCENT = 80.0
    MAX_LOAD_AVG_FACTOR = 2.0  # Relative to CPU count

    def __init__(self, logger=None):
        super().__init__("SystemMonitor", logger)
        self._process = psutil.Process() if PSUTIL_AVAILABLE else None

    def collect_metrics(self) -> List[Metric]:
        """Collect system metrics"""
        metrics = []

        if not PSUTIL_AVAILABLE:
            self._log_warning("psutil not available, skipping system metrics")
            return metrics

        try:
            # CPU metrics
            cpu_percent = psutil.cpu_percent(interval=0.1)
            metrics.append(Metric(
                name="system_cpu_percent",
                value=cpu_percent,
                metric_type=MetricType.GAUGE,
                labels={'host': 'local'},
                unit="percent"
            ))

            cpu_count = psutil.cpu_count()
            metrics.append(Metric(
                name="system_cpu_count",
                value=float(cpu_count),
                metric_type=MetricType.GAUGE,
                labels={'host': 'local'},
                unit="cores"
            ))

            # Per-CPU usage
            per_cpu = psutil.cpu_percent(interval=0.1, percpu=True)
            for i, cpu_pct in enumerate(per_cpu):
                metrics.append(Metric(
                    name="system_cpu_percent_per_core",
                    value=cpu_pct,
                    metric_type=MetricType.GAUGE,
                    labels={'host': 'local', 'core': str(i)},
                    unit="percent"
                ))

            # Memory metrics
            memory = psutil.virtual_memory()
            metrics.append(Metric(
                name="system_memory_total_bytes",
                value=float(memory.total),
                metric_type=MetricType.GAUGE,
                labels={'host': 'local'},
                unit="bytes"
            ))

            metrics.append(Metric(
                name="system_memory_used_bytes",
                value=float(memory.used),
                metric_type=MetricType.GAUGE,
                labels={'host': 'local'},
                unit="bytes"
            ))

            metrics.append(Metric(
                name="system_memory_percent",
                value=memory.percent,
                metric_type=MetricType.GAUGE,
                labels={'host': 'local'},
                unit="percent"
            ))

            metrics.append(Metric(
                name="system_memory_available_bytes",
                value=float(memory.available),
                metric_type=MetricType.GAUGE,
                labels={'host': 'local'},
                unit="bytes"
            ))

            # Swap memory
            swap = psutil.swap_memory()
            metrics.append(Metric(
                name="system_swap_percent",
                value=swap.percent,
                metric_type=MetricType.GAUGE,
                labels={'host': 'local'},
                unit="percent"
            ))

            # Disk metrics
            disk = psutil.disk_usage('/')
            metrics.append(Metric(
                name="system_disk_total_bytes",
                value=float(disk.total),
                metric_type=MetricType.GAUGE,
                labels={'host': 'local', 'mount': '/'},
                unit="bytes"
            ))

            metrics.append(Metric(
                name="system_disk_used_bytes",
                value=float(disk.used),
                metric_type=MetricType.GAUGE,
                labels={'host': 'local', 'mount': '/'},
                unit="bytes"
            ))

            metrics.append(Metric(
                name="system_disk_percent",
                value=disk.percent,
                metric_type=MetricType.GAUGE,
                labels={'host': 'local', 'mount': '/'},
                unit="percent"
            ))

            # Load average (Unix only)
            try:
                load_avg = os.getloadavg()
                metrics.append(Metric(
                    name="system_load_avg_1m",
                    value=load_avg[0],
                    metric_type=MetricType.GAUGE,
                    labels={'host': 'local'},
                    unit="load"
                ))
                metrics.append(Metric(
                    name="system_load_avg_5m",
                    value=load_avg[1],
                    metric_type=MetricType.GAUGE,
                    labels={'host': 'local'},
                    unit="load"
                ))
                metrics.append(Metric(
                    name="system_load_avg_15m",
                    value=load_avg[2],
                    metric_type=MetricType.GAUGE,
                    labels={'host': 'local'},
                    unit="load"
                ))
            except (OSError, AttributeError):
                pass

            # Process-specific metrics
            if self._process:
                proc_cpu = self._process.cpu_percent()
                metrics.append(Metric(
                    name="process_cpu_percent",
                    value=proc_cpu,
                    metric_type=MetricType.GAUGE,
                    labels={'process': 'hft_system'},
                    unit="percent"
                ))

                proc_mem = self._process.memory_info()
                metrics.append(Metric(
                    name="process_memory_rss_bytes",
                    value=float(proc_mem.rss),
                    metric_type=MetricType.GAUGE,
                    labels={'process': 'hft_system'},
                    unit="bytes"
                ))

                # Open files
                try:
                    open_files = len(self._process.open_files())
                    metrics.append(Metric(
                        name="process_open_files",
                        value=float(open_files),
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'hft_system'},
                        unit="files"
                    ))
                except (psutil.AccessDenied, psutil.NoSuchProcess):
                    pass

                # Threads
                try:
                    thread_count = self._process.num_threads()
                    metrics.append(Metric(
                        name="process_threads",
                        value=float(thread_count),
                        metric_type=MetricType.GAUGE,
                        labels={'process': 'hft_system'},
                        unit="threads"
                    ))
                except (psutil.AccessDenied, psutil.NoSuchProcess):
                    pass

            self._store_metrics(metrics)

        except Exception as e:
            self._log_error(f"Error collecting metrics: {e}")

        return metrics

    def health_check(self) -> HealthCheckResult:
        """Perform health check on system resources"""
        start_time = time.time()
        status = HealthStatus.HEALTHY
        message = "System resources are healthy"
        details = {}

        if not PSUTIL_AVAILABLE:
            return HealthCheckResult(
                component="System",
                status=HealthStatus.UNKNOWN,
                message="psutil not available",
                latency_ms=0,
                details={}
            )

        try:
            # CPU check
            cpu_percent = psutil.cpu_percent(interval=0.1)
            details['cpu_percent'] = cpu_percent
            details['cpu_count'] = psutil.cpu_count()

            if cpu_percent > self.MAX_CPU_PERCENT:
                status = HealthStatus.DEGRADED
                message = f"High CPU usage: {cpu_percent:.1f}%"

            # Memory check
            memory = psutil.virtual_memory()
            details['memory_percent'] = memory.percent
            details['memory_available_gb'] = round(memory.available / (1024**3), 2)
            details['memory_total_gb'] = round(memory.total / (1024**3), 2)

            if memory.percent > self.MAX_MEMORY_PERCENT:
                status = HealthStatus.DEGRADED
                message = f"High memory usage: {memory.percent:.1f}%"

            # Disk check
            disk = psutil.disk_usage('/')
            details['disk_percent'] = disk.percent
            details['disk_free_gb'] = round(disk.free / (1024**3), 2)

            if disk.percent > self.MAX_DISK_PERCENT:
                if status == HealthStatus.HEALTHY:
                    status = HealthStatus.DEGRADED
                message = f"High disk usage: {disk.percent:.1f}%"

            # Load average check (Unix only)
            try:
                load_avg = os.getloadavg()
                cpu_count = psutil.cpu_count()
                load_per_cpu = load_avg[0] / cpu_count if cpu_count > 0 else load_avg[0]

                details['load_avg_1m'] = round(load_avg[0], 2)
                details['load_avg_5m'] = round(load_avg[1], 2)
                details['load_avg_15m'] = round(load_avg[2], 2)
                details['load_per_cpu'] = round(load_per_cpu, 2)

                if load_per_cpu > self.MAX_LOAD_AVG_FACTOR:
                    if status == HealthStatus.HEALTHY:
                        status = HealthStatus.DEGRADED
                    message = f"High system load: {load_avg[0]:.2f}"
            except (OSError, AttributeError):
                pass

            # Process-specific checks
            if self._process:
                try:
                    proc_mem = self._process.memory_info()
                    details['process_memory_mb'] = round(proc_mem.rss / (1024**2), 2)
                    details['process_threads'] = self._process.num_threads()
                except (psutil.AccessDenied, psutil.NoSuchProcess):
                    pass

            # Swap check
            swap = psutil.swap_memory()
            details['swap_percent'] = swap.percent
            if swap.percent > 50:
                if status == HealthStatus.HEALTHY:
                    status = HealthStatus.DEGRADED
                message = f"High swap usage: {swap.percent:.1f}%"

        except Exception as e:
            status = HealthStatus.UNHEALTHY
            message = f"Health check error: {str(e)}"
            self._log_error(message)

        latency_ms = (time.time() - start_time) * 1000
        details['check_latency_ms'] = round(latency_ms, 2)

        result = HealthCheckResult(
            component="System",
            status=status,
            message=message,
            latency_ms=latency_ms,
            details=details
        )

        self._last_check = result
        return result

    def get_status(self) -> Dict[str, Any]:
        """Get current system status"""
        status = {
            'name': 'System',
            'status': 'unknown',
            'metrics': {}
        }

        if self._last_check:
            status['status'] = self._last_check.status.value
            status['last_check'] = self._last_check.timestamp.isoformat()
            status['details'] = self._last_check.details

        if PSUTIL_AVAILABLE:
            try:
                status['metrics'] = {
                    'cpu_percent': psutil.cpu_percent(interval=0.1),
                    'memory_percent': psutil.virtual_memory().percent,
                    'disk_percent': psutil.disk_usage('/').percent,
                }
            except Exception:
                pass

        return status

    def get_top_processes(self, n: int = 10, sort_by: str = 'memory') -> List[Dict[str, Any]]:
        """Get top N processes by CPU or memory usage"""
        if not PSUTIL_AVAILABLE:
            return []

        try:
            processes = []
            for proc in psutil.process_iter(['pid', 'name', 'cpu_percent', 'memory_percent']):
                try:
                    pinfo = proc.info
                    processes.append({
                        'pid': pinfo['pid'],
                        'name': pinfo['name'],
                        'cpu_percent': pinfo['cpu_percent'] or 0,
                        'memory_percent': pinfo['memory_percent'] or 0
                    })
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue

            key = 'memory_percent' if sort_by == 'memory' else 'cpu_percent'
            return sorted(processes, key=lambda x: x[key], reverse=True)[:n]

        except Exception as e:
            self._log_error(f"Error getting top processes: {e}")
            return []
