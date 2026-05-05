"""
TimescaleDB Monitor
==================
Monitors TimescaleDB health, connections, hypertables, and query performance.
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


class TimescaleDBMonitor(BaseMonitor):
    """
    Monitor for TimescaleDB Infrastructure

    Tracks:
    - Connection pool status
    - Query performance and latency
    - Hypertable sizes and chunk counts
    - Compression status
    - Cache hit ratio
    - Database size
    """

    # Thresholds
    MAX_CONNECTIONS_PCT = 80.0
    MIN_CACHE_HIT_RATIO = 95.0
    MAX_QUERY_LATENCY_MS = 100
    MAX_DB_SIZE_GB = 100

    def __init__(self, db_connection=None, logger=None):
        super().__init__("TimescaleDBMonitor", logger)
        self.db = db_connection
        self._hypertables_to_monitor = [
            'ticks',
            'signals',
            'orders',
            'positions',
            'trades',
            'metrics'
        ]

    def set_db_connection(self, db_connection) -> None:
        """Set or update database connection"""
        self.db = db_connection

    def add_hypertable_to_monitor(self, table_name: str) -> None:
        """Add a hypertable to the monitoring list"""
        if table_name not in self._hypertables_to_monitor:
            self._hypertables_to_monitor.append(table_name)

    def _execute_query(self, query: str, params: tuple = None) -> Optional[List]:
        """Execute a query and return results"""
        if not self.db:
            return None

        try:
            cursor = self.db.cursor()
            cursor.execute(query, params or ())
            results = cursor.fetchall()
            cursor.close()
            return results
        except Exception as e:
            self._log_error(f"Query error: {e}")
            return None

    def collect_metrics(self) -> List[Metric]:
        """Collect TimescaleDB metrics"""
        metrics = []

        try:
            if not self.db:
                return metrics

            # Connection stats
            conn_stats = self._execute_query("""
                SELECT
                    numbackends as current_connections,
                    (SELECT setting::int FROM pg_settings WHERE name = 'max_connections') as max_connections
                FROM pg_stat_database
                WHERE datname = current_database()
            """)

            if conn_stats and len(conn_stats) > 0:
                current_conn = conn_stats[0][0] or 0
                max_conn = conn_stats[0][1] or 100
                conn_pct = (current_conn / max_conn) * 100 if max_conn > 0 else 0

                metrics.append(Metric(
                    name="timescaledb_connections_current",
                    value=float(current_conn),
                    metric_type=MetricType.GAUGE,
                    labels={'database': 'hft'},
                    unit="connections"
                ))

                metrics.append(Metric(
                    name="timescaledb_connections_max",
                    value=float(max_conn),
                    metric_type=MetricType.GAUGE,
                    labels={'database': 'hft'},
                    unit="connections"
                ))

                metrics.append(Metric(
                    name="timescaledb_connections_percent",
                    value=conn_pct,
                    metric_type=MetricType.GAUGE,
                    labels={'database': 'hft'},
                    unit="percent"
                ))

            # Cache hit ratio
            cache_stats = self._execute_query("""
                SELECT
                    CASE
                        WHEN (blks_hit + blks_read) > 0
                        THEN round((blks_hit::numeric / (blks_hit + blks_read)) * 100, 2)
                        ELSE 100
                    END as cache_hit_ratio
                FROM pg_stat_database
                WHERE datname = current_database()
            """)

            if cache_stats and len(cache_stats) > 0:
                cache_hit_ratio = float(cache_stats[0][0] or 100)
                metrics.append(Metric(
                    name="timescaledb_cache_hit_ratio",
                    value=cache_hit_ratio,
                    metric_type=MetricType.GAUGE,
                    labels={'database': 'hft'},
                    unit="percent"
                ))

            # Database size
            db_size = self._execute_query("""
                SELECT pg_database_size(current_database())
            """)

            if db_size and len(db_size) > 0:
                size_bytes = db_size[0][0] or 0
                size_gb = size_bytes / (1024 * 1024 * 1024)
                metrics.append(Metric(
                    name="timescaledb_size_bytes",
                    value=float(size_bytes),
                    metric_type=MetricType.GAUGE,
                    labels={'database': 'hft'},
                    unit="bytes"
                ))

                metrics.append(Metric(
                    name="timescaledb_size_gb",
                    value=size_gb,
                    metric_type=MetricType.GAUGE,
                    labels={'database': 'hft'},
                    unit="GB"
                ))

            # Hypertable metrics
            for table in self._hypertables_to_monitor:
                try:
                    # Check if hypertable exists and get size
                    table_info = self._execute_query("""
                        SELECT
                            hypertable_size(%s) as total_size,
                            (SELECT count(*) FROM timescaledb_information.chunks
                             WHERE hypertable_name = %s) as chunk_count
                    """, (table, table))

                    if table_info and len(table_info) > 0:
                        total_size = table_info[0][0] or 0
                        chunk_count = table_info[0][1] or 0

                        metrics.append(Metric(
                            name="timescaledb_hypertable_size_bytes",
                            value=float(total_size),
                            metric_type=MetricType.GAUGE,
                            labels={'table': table},
                            unit="bytes"
                        ))

                        metrics.append(Metric(
                            name="timescaledb_hypertable_chunks",
                            value=float(chunk_count),
                            metric_type=MetricType.GAUGE,
                            labels={'table': table},
                            unit="chunks"
                        ))

                except Exception:
                    # Table might not exist
                    pass

            # Transaction stats
            tx_stats = self._execute_query("""
                SELECT
                    xact_commit as commits,
                    xact_rollback as rollbacks,
                    tup_inserted as inserts,
                    tup_updated as updates,
                    tup_deleted as deletes
                FROM pg_stat_database
                WHERE datname = current_database()
            """)

            if tx_stats and len(tx_stats) > 0:
                metrics.append(Metric(
                    name="timescaledb_transactions_commits",
                    value=float(tx_stats[0][0] or 0),
                    metric_type=MetricType.COUNTER,
                    labels={'database': 'hft'},
                    unit="transactions"
                ))

                metrics.append(Metric(
                    name="timescaledb_transactions_rollbacks",
                    value=float(tx_stats[0][1] or 0),
                    metric_type=MetricType.COUNTER,
                    labels={'database': 'hft'},
                    unit="transactions"
                ))

                metrics.append(Metric(
                    name="timescaledb_tuples_inserted",
                    value=float(tx_stats[0][2] or 0),
                    metric_type=MetricType.COUNTER,
                    labels={'database': 'hft'},
                    unit="tuples"
                ))

            self._store_metrics(metrics)

        except Exception as e:
            self._log_error(f"Error collecting metrics: {e}")

        return metrics

    def health_check(self) -> HealthCheckResult:
        """Perform health check on TimescaleDB"""
        start_time = time.time()
        status = HealthStatus.HEALTHY
        message = "TimescaleDB is healthy"
        details = {}

        try:
            if not self.db:
                status = HealthStatus.UNKNOWN
                message = "Database connection not configured"
            else:
                # Simple query test
                query_start = time.time()
                result = self._execute_query("SELECT 1")
                query_latency = (time.time() - query_start) * 1000
                details['query_latency_ms'] = round(query_latency, 2)

                if not result:
                    status = HealthStatus.UNHEALTHY
                    message = "Database query failed"
                elif query_latency > self.MAX_QUERY_LATENCY_MS:
                    status = HealthStatus.DEGRADED
                    message = f"High query latency: {query_latency:.1f}ms"

                # Connection stats
                conn_stats = self._execute_query("""
                    SELECT
                        numbackends as current_connections,
                        (SELECT setting::int FROM pg_settings WHERE name = 'max_connections') as max_connections
                    FROM pg_stat_database
                    WHERE datname = current_database()
                """)

                if conn_stats and len(conn_stats) > 0:
                    current_conn = conn_stats[0][0] or 0
                    max_conn = conn_stats[0][1] or 100
                    conn_pct = (current_conn / max_conn) * 100 if max_conn > 0 else 0

                    details['current_connections'] = current_conn
                    details['max_connections'] = max_conn
                    details['connections_percent'] = round(conn_pct, 2)

                    if conn_pct > self.MAX_CONNECTIONS_PCT:
                        status = HealthStatus.DEGRADED
                        message = f"High connection usage: {conn_pct:.1f}%"

                # Cache hit ratio
                cache_stats = self._execute_query("""
                    SELECT
                        CASE
                            WHEN (blks_hit + blks_read) > 0
                            THEN round((blks_hit::numeric / (blks_hit + blks_read)) * 100, 2)
                            ELSE 100
                        END as cache_hit_ratio
                    FROM pg_stat_database
                    WHERE datname = current_database()
                """)

                if cache_stats and len(cache_stats) > 0:
                    cache_hit_ratio = float(cache_stats[0][0] or 100)
                    details['cache_hit_ratio'] = cache_hit_ratio

                    if cache_hit_ratio < self.MIN_CACHE_HIT_RATIO:
                        if status == HealthStatus.HEALTHY:
                            status = HealthStatus.DEGRADED
                        message = f"Low cache hit ratio: {cache_hit_ratio:.1f}%"

                # Database size
                db_size = self._execute_query("""
                    SELECT pg_database_size(current_database())
                """)

                if db_size and len(db_size) > 0:
                    size_bytes = db_size[0][0] or 0
                    size_gb = size_bytes / (1024 * 1024 * 1024)
                    details['database_size_gb'] = round(size_gb, 2)

                    if size_gb > self.MAX_DB_SIZE_GB:
                        if status == HealthStatus.HEALTHY:
                            status = HealthStatus.DEGRADED
                        message = f"Large database size: {size_gb:.1f}GB"

                # TimescaleDB extension check
                ts_check = self._execute_query("""
                    SELECT default_version, installed_version
                    FROM pg_available_extensions
                    WHERE name = 'timescaledb'
                """)

                if ts_check and len(ts_check) > 0:
                    details['timescaledb_version'] = ts_check[0][1]
                else:
                    status = HealthStatus.UNHEALTHY
                    message = "TimescaleDB extension not installed"

                # Hypertable health
                hypertable_health = {}
                for table in self._hypertables_to_monitor:
                    try:
                        table_info = self._execute_query("""
                            SELECT
                                hypertable_size(%s) as total_size,
                                (SELECT count(*) FROM timescaledb_information.chunks
                                 WHERE hypertable_name = %s) as chunk_count
                        """, (table, table))

                        if table_info and len(table_info) > 0:
                            hypertable_health[table] = {
                                'size_mb': round((table_info[0][0] or 0) / (1024 * 1024), 2),
                                'chunks': table_info[0][1] or 0
                            }
                    except Exception:
                        hypertable_health[table] = {'error': 'Table not found'}

                details['hypertables'] = hypertable_health

        except Exception as e:
            status = HealthStatus.UNHEALTHY
            message = f"Health check error: {str(e)}"
            self._log_error(message)

        latency_ms = (time.time() - start_time) * 1000
        details['check_latency_ms'] = round(latency_ms, 2)

        result = HealthCheckResult(
            component="TimescaleDB",
            status=status,
            message=message,
            latency_ms=latency_ms,
            details=details
        )

        self._last_check = result
        return result

    def get_status(self) -> Dict[str, Any]:
        """Get current TimescaleDB status"""
        status = {
            'name': 'TimescaleDB',
            'status': 'unknown',
            'metrics': {}
        }

        if self._last_check:
            status['status'] = self._last_check.status.value
            status['last_check'] = self._last_check.timestamp.isoformat()
            status['details'] = self._last_check.details

        return status

    def get_slow_queries(self, min_duration_ms: float = 100, limit: int = 10) -> List[Dict[str, Any]]:
        """Get slow queries from pg_stat_statements"""
        if not self.db:
            return []

        try:
            results = self._execute_query("""
                SELECT
                    query,
                    calls,
                    round((total_exec_time / calls)::numeric, 2) as avg_time_ms,
                    round(total_exec_time::numeric, 2) as total_time_ms
                FROM pg_stat_statements
                WHERE (total_exec_time / NULLIF(calls, 0)) > %s
                ORDER BY total_exec_time DESC
                LIMIT %s
            """, (min_duration_ms, limit))

            if results:
                return [
                    {
                        'query': row[0][:200],  # Truncate long queries
                        'calls': row[1],
                        'avg_time_ms': row[2],
                        'total_time_ms': row[3]
                    }
                    for row in results
                ]
        except Exception as e:
            self._log_error(f"Error getting slow queries: {e}")

        return []

    def get_compression_stats(self) -> Dict[str, Any]:
        """Get compression statistics for hypertables"""
        if not self.db:
            return {}

        try:
            results = self._execute_query("""
                SELECT
                    hypertable_name,
                    total_chunks,
                    compressed_chunks,
                    CASE WHEN total_chunks > 0
                         THEN round((compressed_chunks::numeric / total_chunks) * 100, 2)
                         ELSE 0
                    END as compression_pct
                FROM (
                    SELECT
                        hypertable_name,
                        count(*) as total_chunks,
                        count(*) FILTER (WHERE is_compressed = true) as compressed_chunks
                    FROM timescaledb_information.chunks
                    GROUP BY hypertable_name
                ) subq
            """)

            if results:
                return {
                    row[0]: {
                        'total_chunks': row[1],
                        'compressed_chunks': row[2],
                        'compression_percent': row[3]
                    }
                    for row in results
                }
        except Exception as e:
            self._log_error(f"Error getting compression stats: {e}")

        return {}
