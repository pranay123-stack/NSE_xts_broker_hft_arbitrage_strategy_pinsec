"""
Network Monitor
===============
Monitors network connectivity, bandwidth, and connection status.
"""

import socket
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


class NetworkMonitor(BaseMonitor):
    """
    Monitor for Network Health

    Tracks:
    - Network I/O (bytes sent/received)
    - Connection count by state
    - Endpoint connectivity
    - Network errors
    """

    # Thresholds
    MAX_CONNECTION_COUNT = 10000
    MAX_ERROR_RATE = 1.0  # percentage
    MAX_PING_LATENCY_MS = 100

    def __init__(self, logger=None):
        super().__init__("NetworkMonitor", logger)
        self._endpoints_to_check = []
        self._last_bytes_sent = 0
        self._last_bytes_recv = 0
        self._last_check_time = datetime.now()

    def add_endpoint(self, host: str, port: int, name: str = None) -> None:
        """Add an endpoint to monitor"""
        self._endpoints_to_check.append({
            'host': host,
            'port': port,
            'name': name or f"{host}:{port}"
        })

    def collect_metrics(self) -> List[Metric]:
        """Collect network metrics"""
        metrics = []

        if not PSUTIL_AVAILABLE:
            self._log_warning("psutil not available, skipping network metrics")
            return metrics

        try:
            # Network I/O
            net_io = psutil.net_io_counters()

            metrics.append(Metric(
                name="network_bytes_sent_total",
                value=float(net_io.bytes_sent),
                metric_type=MetricType.COUNTER,
                labels={'host': 'local'},
                unit="bytes"
            ))

            metrics.append(Metric(
                name="network_bytes_recv_total",
                value=float(net_io.bytes_recv),
                metric_type=MetricType.COUNTER,
                labels={'host': 'local'},
                unit="bytes"
            ))

            # Calculate throughput
            now = datetime.now()
            elapsed = (now - self._last_check_time).total_seconds()
            if elapsed > 0 and self._last_bytes_sent > 0:
                sent_rate = (net_io.bytes_sent - self._last_bytes_sent) / elapsed
                recv_rate = (net_io.bytes_recv - self._last_bytes_recv) / elapsed

                metrics.append(Metric(
                    name="network_bytes_sent_per_sec",
                    value=sent_rate,
                    metric_type=MetricType.GAUGE,
                    labels={'host': 'local'},
                    unit="bytes/sec"
                ))

                metrics.append(Metric(
                    name="network_bytes_recv_per_sec",
                    value=recv_rate,
                    metric_type=MetricType.GAUGE,
                    labels={'host': 'local'},
                    unit="bytes/sec"
                ))

            self._last_bytes_sent = net_io.bytes_sent
            self._last_bytes_recv = net_io.bytes_recv
            self._last_check_time = now

            # Packets and errors
            metrics.append(Metric(
                name="network_packets_sent",
                value=float(net_io.packets_sent),
                metric_type=MetricType.COUNTER,
                labels={'host': 'local'},
                unit="packets"
            ))

            metrics.append(Metric(
                name="network_packets_recv",
                value=float(net_io.packets_recv),
                metric_type=MetricType.COUNTER,
                labels={'host': 'local'},
                unit="packets"
            ))

            metrics.append(Metric(
                name="network_errors_in",
                value=float(net_io.errin),
                metric_type=MetricType.COUNTER,
                labels={'host': 'local'},
                unit="errors"
            ))

            metrics.append(Metric(
                name="network_errors_out",
                value=float(net_io.errout),
                metric_type=MetricType.COUNTER,
                labels={'host': 'local'},
                unit="errors"
            ))

            metrics.append(Metric(
                name="network_drop_in",
                value=float(net_io.dropin),
                metric_type=MetricType.COUNTER,
                labels={'host': 'local'},
                unit="packets"
            ))

            metrics.append(Metric(
                name="network_drop_out",
                value=float(net_io.dropout),
                metric_type=MetricType.COUNTER,
                labels={'host': 'local'},
                unit="packets"
            ))

            # Connection count by state
            connections = psutil.net_connections(kind='inet')
            conn_by_state = {}
            for conn in connections:
                state = conn.status
                conn_by_state[state] = conn_by_state.get(state, 0) + 1

            for state, count in conn_by_state.items():
                metrics.append(Metric(
                    name="network_connections",
                    value=float(count),
                    metric_type=MetricType.GAUGE,
                    labels={'host': 'local', 'state': state},
                    unit="connections"
                ))

            total_connections = len(connections)
            metrics.append(Metric(
                name="network_connections_total",
                value=float(total_connections),
                metric_type=MetricType.GAUGE,
                labels={'host': 'local'},
                unit="connections"
            ))

            # Endpoint connectivity
            for endpoint in self._endpoints_to_check:
                latency = self._check_endpoint_latency(endpoint['host'], endpoint['port'])
                if latency is not None:
                    metrics.append(Metric(
                        name="network_endpoint_latency_ms",
                        value=latency,
                        metric_type=MetricType.GAUGE,
                        labels={'endpoint': endpoint['name']},
                        unit="ms"
                    ))

            self._store_metrics(metrics)

        except Exception as e:
            self._log_error(f"Error collecting metrics: {e}")

        return metrics

    def _check_endpoint_latency(self, host: str, port: int, timeout: float = 5.0) -> Optional[float]:
        """Check latency to an endpoint"""
        try:
            start = time.time()
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            sock.connect((host, port))
            sock.close()
            latency_ms = (time.time() - start) * 1000
            return round(latency_ms, 2)
        except Exception:
            return None

    def health_check(self) -> HealthCheckResult:
        """Perform health check on network"""
        start_time = time.time()
        status = HealthStatus.HEALTHY
        message = "Network is healthy"
        details = {}

        if not PSUTIL_AVAILABLE:
            return HealthCheckResult(
                component="Network",
                status=HealthStatus.UNKNOWN,
                message="psutil not available",
                latency_ms=0,
                details={}
            )

        try:
            # Network I/O
            net_io = psutil.net_io_counters()
            details['bytes_sent'] = net_io.bytes_sent
            details['bytes_recv'] = net_io.bytes_recv
            details['packets_sent'] = net_io.packets_sent
            details['packets_recv'] = net_io.packets_recv

            # Error rates
            total_packets = net_io.packets_sent + net_io.packets_recv
            total_errors = net_io.errin + net_io.errout
            error_rate = (total_errors / total_packets * 100) if total_packets > 0 else 0
            details['error_rate_pct'] = round(error_rate, 4)

            if error_rate > self.MAX_ERROR_RATE:
                status = HealthStatus.DEGRADED
                message = f"High network error rate: {error_rate:.2f}%"

            # Connection count
            connections = psutil.net_connections(kind='inet')
            total_connections = len(connections)
            details['total_connections'] = total_connections

            if total_connections > self.MAX_CONNECTION_COUNT:
                if status == HealthStatus.HEALTHY:
                    status = HealthStatus.DEGRADED
                message = f"High connection count: {total_connections}"

            # Connection states
            conn_by_state = {}
            for conn in connections:
                state = conn.status
                conn_by_state[state] = conn_by_state.get(state, 0) + 1
            details['connections_by_state'] = conn_by_state

            # Endpoint checks
            endpoint_status = {}
            for endpoint in self._endpoints_to_check:
                latency = self._check_endpoint_latency(endpoint['host'], endpoint['port'])
                endpoint_status[endpoint['name']] = {
                    'reachable': latency is not None,
                    'latency_ms': latency
                }

                if latency is None:
                    if status == HealthStatus.HEALTHY:
                        status = HealthStatus.DEGRADED
                    message = f"Endpoint unreachable: {endpoint['name']}"
                elif latency > self.MAX_PING_LATENCY_MS:
                    if status == HealthStatus.HEALTHY:
                        status = HealthStatus.DEGRADED
                    message = f"High latency to {endpoint['name']}: {latency:.1f}ms"

            details['endpoints'] = endpoint_status

        except Exception as e:
            status = HealthStatus.UNHEALTHY
            message = f"Health check error: {str(e)}"
            self._log_error(message)

        latency_ms = (time.time() - start_time) * 1000
        details['check_latency_ms'] = round(latency_ms, 2)

        result = HealthCheckResult(
            component="Network",
            status=status,
            message=message,
            latency_ms=latency_ms,
            details=details
        )

        self._last_check = result
        return result

    def get_status(self) -> Dict[str, Any]:
        """Get current network status"""
        status = {
            'name': 'Network',
            'status': 'unknown',
            'metrics': {}
        }

        if self._last_check:
            status['status'] = self._last_check.status.value
            status['last_check'] = self._last_check.timestamp.isoformat()
            status['details'] = self._last_check.details

        if PSUTIL_AVAILABLE:
            try:
                net_io = psutil.net_io_counters()
                status['metrics'] = {
                    'bytes_sent': net_io.bytes_sent,
                    'bytes_recv': net_io.bytes_recv,
                    'total_connections': len(psutil.net_connections(kind='inet'))
                }
            except Exception:
                pass

        return status

    def check_port_open(self, host: str, port: int, timeout: float = 5.0) -> bool:
        """Check if a specific port is open"""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            result = sock.connect_ex((host, port))
            sock.close()
            return result == 0
        except Exception:
            return False
