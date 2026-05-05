"""
Redis Monitor
=============
Monitors Redis server health, memory, streams, and performance.
"""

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


class RedisMonitor(BaseMonitor):
    """
    Monitor for Redis Infrastructure

    Tracks:
    - Memory usage and fragmentation
    - Connection pool status
    - Stream lengths and consumer groups
    - Command latency
    - Keyspace statistics
    """

    # Thresholds
    MAX_MEMORY_USAGE_PCT = 85.0
    MAX_FRAGMENTATION_RATIO = 1.5
    MAX_CONNECTED_CLIENTS = 1000
    MAX_COMMAND_LATENCY_MS = 10
    MAX_STREAM_LENGTH = 50000

    def __init__(self, redis_client=None, logger=None):
        super().__init__("RedisMonitor", logger)
        self.redis = redis_client
        self._streams_to_monitor = [
            'xts:ticks',
            'xts:signals',
            'xts:approved_signals',
            'xts:orders',
            'xts:order_updates',
            'xts:dlq'
        ]

    def set_redis_client(self, redis_client) -> None:
        """Set or update Redis client"""
        self.redis = redis_client

    def add_stream_to_monitor(self, stream_name: str) -> None:
        """Add a stream to the monitoring list"""
        if stream_name not in self._streams_to_monitor:
            self._streams_to_monitor.append(stream_name)

    def collect_metrics(self) -> List[Metric]:
        """Collect Redis metrics"""
        metrics = []

        try:
            if not self.redis:
                return metrics

            # Get INFO from Redis
            info = self.redis.info()

            # Memory metrics
            used_memory = info.get('used_memory', 0)
            max_memory = info.get('maxmemory', 0) or info.get('total_system_memory', 1)
            memory_usage_pct = (used_memory / max_memory) * 100 if max_memory > 0 else 0

            metrics.append(Metric(
                name="redis_memory_used_bytes",
                value=float(used_memory),
                metric_type=MetricType.GAUGE,
                labels={'instance': 'primary'},
                unit="bytes"
            ))

            metrics.append(Metric(
                name="redis_memory_usage_percent",
                value=memory_usage_pct,
                metric_type=MetricType.GAUGE,
                labels={'instance': 'primary'},
                unit="percent"
            ))

            # Memory fragmentation
            fragmentation = info.get('mem_fragmentation_ratio', 1.0)
            metrics.append(Metric(
                name="redis_memory_fragmentation_ratio",
                value=float(fragmentation),
                metric_type=MetricType.GAUGE,
                labels={'instance': 'primary'},
                unit="ratio"
            ))

            # Connections
            connected_clients = info.get('connected_clients', 0)
            metrics.append(Metric(
                name="redis_connected_clients",
                value=float(connected_clients),
                metric_type=MetricType.GAUGE,
                labels={'instance': 'primary'},
                unit="clients"
            ))

            blocked_clients = info.get('blocked_clients', 0)
            metrics.append(Metric(
                name="redis_blocked_clients",
                value=float(blocked_clients),
                metric_type=MetricType.GAUGE,
                labels={'instance': 'primary'},
                unit="clients"
            ))

            # Commands processed
            total_commands = info.get('total_commands_processed', 0)
            metrics.append(Metric(
                name="redis_total_commands_processed",
                value=float(total_commands),
                metric_type=MetricType.COUNTER,
                labels={'instance': 'primary'},
                unit="commands"
            ))

            # Instantaneous ops/sec
            ops_per_sec = info.get('instantaneous_ops_per_sec', 0)
            metrics.append(Metric(
                name="redis_ops_per_second",
                value=float(ops_per_sec),
                metric_type=MetricType.GAUGE,
                labels={'instance': 'primary'},
                unit="ops/sec"
            ))

            # Keyspace hits/misses
            keyspace_hits = info.get('keyspace_hits', 0)
            keyspace_misses = info.get('keyspace_misses', 0)
            total_ops = keyspace_hits + keyspace_misses
            hit_rate = (keyspace_hits / total_ops * 100) if total_ops > 0 else 100

            metrics.append(Metric(
                name="redis_keyspace_hit_rate",
                value=hit_rate,
                metric_type=MetricType.GAUGE,
                labels={'instance': 'primary'},
                unit="percent"
            ))

            # Stream metrics
            for stream_name in self._streams_to_monitor:
                try:
                    stream_info = self.redis.xinfo_stream(stream_name)
                    stream_length = stream_info.get('length', 0)

                    metrics.append(Metric(
                        name="redis_stream_length",
                        value=float(stream_length),
                        metric_type=MetricType.GAUGE,
                        labels={'stream': stream_name},
                        unit="messages"
                    ))

                    # Consumer groups
                    groups = stream_info.get('groups', 0)
                    metrics.append(Metric(
                        name="redis_stream_consumer_groups",
                        value=float(groups),
                        metric_type=MetricType.GAUGE,
                        labels={'stream': stream_name},
                        unit="groups"
                    ))

                except Exception:
                    # Stream might not exist yet
                    pass

            self._store_metrics(metrics)

        except Exception as e:
            self._log_error(f"Error collecting metrics: {e}")

        return metrics

    def health_check(self) -> HealthCheckResult:
        """Perform health check on Redis"""
        start_time = time.time()
        status = HealthStatus.HEALTHY
        message = "Redis is healthy"
        details = {}

        try:
            if not self.redis:
                status = HealthStatus.UNKNOWN
                message = "Redis client not configured"
            else:
                # PING test
                ping_start = time.time()
                ping_result = self.redis.ping()
                ping_latency = (time.time() - ping_start) * 1000
                details['ping_latency_ms'] = round(ping_latency, 2)

                if not ping_result:
                    status = HealthStatus.UNHEALTHY
                    message = "Redis PING failed"
                elif ping_latency > self.MAX_COMMAND_LATENCY_MS:
                    status = HealthStatus.DEGRADED
                    message = f"High Redis latency: {ping_latency:.1f}ms"

                # Get INFO
                info = self.redis.info()

                # Memory check
                used_memory = info.get('used_memory', 0)
                max_memory = info.get('maxmemory', 0) or info.get('total_system_memory', 1)
                memory_usage_pct = (used_memory / max_memory) * 100 if max_memory > 0 else 0
                details['memory_usage_pct'] = round(memory_usage_pct, 2)
                details['used_memory_mb'] = round(used_memory / (1024 * 1024), 2)

                if memory_usage_pct > self.MAX_MEMORY_USAGE_PCT:
                    status = HealthStatus.DEGRADED
                    message = f"High memory usage: {memory_usage_pct:.1f}%"

                # Fragmentation check
                fragmentation = info.get('mem_fragmentation_ratio', 1.0)
                details['fragmentation_ratio'] = round(fragmentation, 2)

                if fragmentation > self.MAX_FRAGMENTATION_RATIO:
                    if status == HealthStatus.HEALTHY:
                        status = HealthStatus.DEGRADED
                    message = f"High memory fragmentation: {fragmentation:.2f}"

                # Connection check
                connected_clients = info.get('connected_clients', 0)
                details['connected_clients'] = connected_clients

                if connected_clients > self.MAX_CONNECTED_CLIENTS:
                    status = HealthStatus.DEGRADED
                    message = f"High client count: {connected_clients}"

                # Stream health
                stream_health = {}
                for stream_name in self._streams_to_monitor:
                    try:
                        stream_info = self.redis.xinfo_stream(stream_name)
                        length = stream_info.get('length', 0)
                        stream_health[stream_name] = {
                            'length': length,
                            'groups': stream_info.get('groups', 0)
                        }

                        if length > self.MAX_STREAM_LENGTH:
                            if status == HealthStatus.HEALTHY:
                                status = HealthStatus.DEGRADED
                            message = f"Stream {stream_name} too long: {length}"
                    except Exception:
                        stream_health[stream_name] = {'error': 'Stream not found'}

                details['streams'] = stream_health

                # Ops per second
                details['ops_per_sec'] = info.get('instantaneous_ops_per_sec', 0)

                # Uptime
                details['uptime_seconds'] = info.get('uptime_in_seconds', 0)

        except Exception as e:
            status = HealthStatus.UNHEALTHY
            message = f"Health check error: {str(e)}"
            self._log_error(message)

        latency_ms = (time.time() - start_time) * 1000
        details['check_latency_ms'] = round(latency_ms, 2)

        result = HealthCheckResult(
            component="Redis",
            status=status,
            message=message,
            latency_ms=latency_ms,
            details=details
        )

        self._last_check = result
        return result

    def get_status(self) -> Dict[str, Any]:
        """Get current Redis status"""
        status = {
            'name': 'Redis',
            'status': 'unknown',
            'metrics': {}
        }

        if self._last_check:
            status['status'] = self._last_check.status.value
            status['last_check'] = self._last_check.timestamp.isoformat()
            status['details'] = self._last_check.details

        if self.redis:
            try:
                info = self.redis.info()
                status['metrics'] = {
                    'used_memory_mb': round(info.get('used_memory', 0) / (1024 * 1024), 2),
                    'connected_clients': info.get('connected_clients', 0),
                    'ops_per_sec': info.get('instantaneous_ops_per_sec', 0),
                    'uptime_seconds': info.get('uptime_in_seconds', 0),
                }
            except Exception:
                pass

        return status

    def get_stream_info(self, stream_name: str) -> Optional[Dict[str, Any]]:
        """Get detailed info about a specific stream"""
        if not self.redis:
            return None

        try:
            stream_info = self.redis.xinfo_stream(stream_name)

            # Get consumer groups info
            groups_info = []
            try:
                groups = self.redis.xinfo_groups(stream_name)
                for group in groups:
                    groups_info.append({
                        'name': group.get('name'),
                        'consumers': group.get('consumers', 0),
                        'pending': group.get('pending', 0),
                        'last_delivered_id': group.get('last-delivered-id')
                    })
            except Exception:
                pass

            return {
                'stream': stream_name,
                'length': stream_info.get('length', 0),
                'first_entry': stream_info.get('first-entry'),
                'last_entry': stream_info.get('last-entry'),
                'groups_count': stream_info.get('groups', 0),
                'groups': groups_info
            }

        except Exception as e:
            self._log_error(f"Error getting stream info: {e}")
            return None

    def get_pending_messages(self, stream_name: str, group_name: str) -> int:
        """Get count of pending messages in a consumer group"""
        if not self.redis:
            return 0

        try:
            pending_info = self.redis.xpending(stream_name, group_name)
            return pending_info.get('pending', 0) if pending_info else 0
        except Exception:
            return 0
