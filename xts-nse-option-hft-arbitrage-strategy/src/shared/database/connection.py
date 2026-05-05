"""
Database Connection Pool Manager
================================
Centralized connection pool for TimescaleDB.

Single shared connection pool used by all components:
- OMS, Risk, Strategy, Execution, Position Manager

Architecture:
    OMS ───────┐
    Risk ──────┼──► ConnectionPool (8-25 connections) ──► TimescaleDB
    Strategy ──┤
    Execution ─┘

HFT Optimizations:
- Aggressive query timeouts (500ms default, configurable per-query)
- Larger connection pool for high concurrency
- Query timing metrics
- Pre-warmed connections
"""

import psycopg2
from psycopg2 import pool
from psycopg2.extensions import connection as Connection
from contextlib import contextmanager
from typing import Optional, Dict, Any, List, Tuple
import threading
import time
import os

from src.shared.error_management import (
    DatabaseException,
    DatabaseConnectionException,
    DatabaseQueryException,
    log_exception,
)


# HFT Query timeout configurations (milliseconds)
class QueryTimeout:
    """Query timeout settings for different operation types."""
    CRITICAL_WRITE = 100      # Order inserts, position updates
    NORMAL_WRITE = 250        # Signal saves, non-critical writes
    FAST_READ = 200           # Active positions, pending orders
    NORMAL_READ = 500         # Daily queries, reports
    BATCH_OPERATION = 2000    # Bulk inserts, EOD processing
    DEFAULT = 500             # Default timeout


class ConnectionPool:
    """
    Centralized database connection pool

    Thread-safe singleton pattern ensures only ONE pool exists.

    Usage:
        # Initialize once at startup
        pool = ConnectionPool.get_instance()

        # All components use same pool
        with pool.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM positions")
    """

    _instance = None
    _lock = threading.Lock()

    def __init__(
        self,
        host: str = "localhost",
        port: int = 5432,
        database: str = "trading_state",
        user: str = "trading_user",
        password: str = "trading_password",
        min_connections: int = 8,
        max_connections: int = 25,
        default_timeout_ms: int = 500,
        logger=None
    ):
        """
        Initialize connection pool

        IMPORTANT: Use get_instance() instead of calling this directly

        Args:
            host: Database host
            port: Database port
            database: Database name
            user: Database user
            password: Database password
            min_connections: Minimum pool size (default: 8 for HFT)
            max_connections: Maximum pool size (default: 25 for HFT)
            default_timeout_ms: Default query timeout in ms (default: 500ms)
            logger: Logger instance
        """
        self.host = host
        self.port = port
        self.database = database
        self.user = user
        self.min_connections = min_connections
        self.max_connections = max_connections
        self.default_timeout_ms = default_timeout_ms
        self.logger = logger

        # Create connection pool with HFT-optimized settings
        try:
            self._pool = psycopg2.pool.ThreadedConnectionPool(
                minconn=min_connections,
                maxconn=max_connections,
                host=host,
                port=port,
                database=database,
                user=user,
                password=password,
                connect_timeout=3,  # Faster connection timeout
                options=f'-c statement_timeout={default_timeout_ms}'  # HFT: 500ms default
            )

            self._log_info(
                f"Connection pool created | {host}:{port}/{database} | "
                f"Pool: {min_connections}-{max_connections} connections | "
                f"Timeout: {default_timeout_ms}ms"
            )

            # Track stats
            self._connections_acquired = 0
            self._connections_released = 0
            self._active_connections = 0
            self._stats_lock = threading.Lock()

            # Query timing metrics
            self._query_count = 0
            self._total_query_time_us = 0
            self._slow_query_count = 0
            self._slow_query_threshold_us = 100000  # 100ms

            # Pre-warm connections
            self._prewarm_connections()

        except psycopg2.OperationalError as e:
            self._log_error(f"Failed to create connection pool: {e}")
            raise DatabaseConnectionException(
                host=host,
                port=port,
                message=f"Failed to connect to database: {e}"
            )
        except Exception as e:
            self._log_error(f"Failed to create connection pool: {e}")
            raise DatabaseException(message=f"Database pool creation failed: {e}")

    def _prewarm_connections(self) -> None:
        """Pre-warm minimum connections for faster first queries."""
        try:
            connections = []
            for _ in range(self.min_connections):
                conn = self._pool.getconn()
                connections.append(conn)

            for conn in connections:
                self._pool.putconn(conn)

            self._log_info(f"Pre-warmed {len(connections)} connections")
        except Exception as e:
            self._log_error(f"Failed to pre-warm connections: {e}")

    def _log_info(self, message: str) -> None:
        """Log info message"""
        if self.logger:
            self.logger.info(message)

    def _log_error(self, message: str) -> None:
        """Log error message"""
        if self.logger:
            self.logger.error(message)

    def _log_debug(self, message: str) -> None:
        """Log debug message"""
        if self.logger:
            self.logger.debug(message)

    @classmethod
    def get_instance(cls, config: Dict[str, Any] = None, logger=None) -> 'ConnectionPool':
        """
        Get singleton instance of connection pool

        Thread-safe lazy initialization

        Args:
            config: Database configuration dict (required on first call)
                   Keys: host, port, database, user, password, min_connections, max_connections
            logger: Logger instance

        Returns:
            ConnectionPool instance

        Usage:
            # First call (initialization)
            pool = ConnectionPool.get_instance(config, logger)

            # Subsequent calls (just get instance)
            pool = ConnectionPool.get_instance()
        """
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    if config is None:
                        # Try to load from environment
                        config = cls._load_from_env()

                    cls._instance = cls(
                        host=config.get('host', 'localhost'),
                        port=config.get('port', 5432),
                        database=config.get('database', 'trading_state'),
                        user=config.get('user', 'trading_user'),
                        password=config.get('password', 'trading_password'),
                        min_connections=config.get('min_connections', 2),
                        max_connections=config.get('max_connections', 10),
                        logger=logger
                    )

        return cls._instance

    @classmethod
    def _load_from_env(cls) -> Dict[str, Any]:
        """Load configuration from environment variables"""
        return {
            'host': os.getenv('TIMESCALE_HOST', 'localhost'),
            'port': int(os.getenv('TIMESCALE_PORT', '5432')),
            'database': os.getenv('TIMESCALE_DATABASE', 'trading_state'),
            'user': os.getenv('TIMESCALE_USER', 'trading_user'),
            'password': os.getenv('TIMESCALE_PASSWORD', 'trading_password'),
            'min_connections': int(os.getenv('TIMESCALE_MIN_CONNECTIONS', '8')),
            'max_connections': int(os.getenv('TIMESCALE_MAX_CONNECTIONS', '25')),
            'default_timeout_ms': int(os.getenv('TIMESCALE_QUERY_TIMEOUT_MS', '500'))
        }

    @classmethod
    def reset_instance(cls) -> None:
        """Reset singleton instance (for testing)"""
        with cls._lock:
            if cls._instance:
                cls._instance.close_all()
            cls._instance = None

    @contextmanager
    def get_connection(self, timeout_ms: int = None) -> Connection:
        """
        Get connection from pool (context manager)

        Automatically:
        - Gets connection from pool
        - Sets per-query timeout if specified
        - Commits on success
        - Rolls back on error
        - Returns connection to pool

        Args:
            timeout_ms: Optional per-query timeout in milliseconds.
                       Use QueryTimeout constants for HFT operations.

        Usage:
            # Default timeout
            with pool.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("INSERT INTO orders ...")

            # Fast timeout for critical operations
            with pool.get_connection(timeout_ms=QueryTimeout.CRITICAL_WRITE) as conn:
                with conn.cursor() as cur:
                    cur.execute("INSERT INTO orders ...")

        Yields:
            psycopg2 connection
        """
        conn = None
        try:
            conn = self._pool.getconn()
            with self._stats_lock:
                self._connections_acquired += 1
                self._active_connections += 1

            # Set per-query timeout if specified
            if timeout_ms is not None:
                with conn.cursor() as cur:
                    cur.execute(f"SET statement_timeout = {timeout_ms}")

            self._log_debug(f"Connection acquired | Active: {self._active_connections}")

            yield conn

            # Commit if no exception
            conn.commit()

            # Reset timeout to default for connection reuse
            if timeout_ms is not None:
                with conn.cursor() as cur:
                    cur.execute(f"SET statement_timeout = {self.default_timeout_ms}")
                conn.commit()

        except psycopg2.OperationalError as e:
            if conn:
                conn.rollback()
            self._log_error(f"Database connection error: {e}")
            raise DatabaseConnectionException(
                host=self.host,
                port=self.port,
                message=f"Database operation failed: {e}"
            )
        except psycopg2.Error as e:
            if conn:
                conn.rollback()
            self._log_error(f"Database query error: {e}")
            raise DatabaseQueryException(
                query="context_managed_query",
                error=str(e),
                message=f"Database query failed: {e}"
            )
        except Exception as e:
            if conn:
                conn.rollback()
                self._log_error(f"Transaction rolled back: {e}")
            raise

        finally:
            if conn:
                self._pool.putconn(conn)
                with self._stats_lock:
                    self._active_connections -= 1
                    self._connections_released += 1
                self._log_debug(f"Connection released | Active: {self._active_connections}")

    def execute_query(
        self,
        query: str,
        params: Tuple = None,
        fetch: bool = True,
        timeout_ms: int = None
    ) -> Optional[List]:
        """
        Execute query with connection from pool

        Args:
            query: SQL query
            params: Query parameters (optional)
            fetch: Whether to fetch results
            timeout_ms: Optional query timeout in ms

        Returns:
            Query results if fetch=True, else None

        Usage:
            # SELECT query
            results = pool.execute_query(
                "SELECT * FROM positions WHERE symbol = %s",
                ('NIFTY',)
            )

            # INSERT query with fast timeout
            pool.execute_query(
                "INSERT INTO orders (symbol, side, qty) VALUES (%s, %s, %s)",
                ('NIFTY', 'BUY', 100),
                fetch=False,
                timeout_ms=QueryTimeout.CRITICAL_WRITE
            )
        """
        start_time = time.perf_counter_ns()

        with self.get_connection(timeout_ms=timeout_ms) as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)

                result = cur.fetchall() if fetch else None

        # Track query timing
        elapsed_us = (time.perf_counter_ns() - start_time) // 1000
        self._record_query_timing(elapsed_us)

        return result

    def _record_query_timing(self, elapsed_us: int) -> None:
        """Record query timing metrics."""
        with self._stats_lock:
            self._query_count += 1
            self._total_query_time_us += elapsed_us
            if elapsed_us > self._slow_query_threshold_us:
                self._slow_query_count += 1
                self._log_error(f"SLOW QUERY: {elapsed_us}us")

    def execute_query_dict(
        self,
        query: str,
        params: Tuple = None
    ) -> List[Dict[str, Any]]:
        """
        Execute query and return results as list of dicts

        Args:
            query: SQL query
            params: Query parameters

        Returns:
            List of dicts with column names as keys
        """
        import psycopg2.extras

        with self.get_connection() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(query, params)
                rows = cur.fetchall()
                return [dict(row) for row in rows]

    def health_check(self) -> bool:
        """
        Check if database connection is healthy

        Returns:
            True if healthy, False otherwise
        """
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
                    result = cur.fetchone()
                    return result[0] == 1
        except Exception as e:
            self._log_error(f"Health check failed: {e}")
            return False

    def get_stats(self) -> Dict[str, Any]:
        """
        Get connection pool and query statistics

        Returns:
            Dict with pool and query timing stats
        """
        with self._stats_lock:
            avg_query_us = (
                self._total_query_time_us / self._query_count
                if self._query_count > 0 else 0
            )
            return {
                'host': self.host,
                'port': self.port,
                'database': self.database,
                'min_connections': self.min_connections,
                'max_connections': self.max_connections,
                'active_connections': self._active_connections,
                'connections_acquired': self._connections_acquired,
                'connections_released': self._connections_released,
                # Query timing metrics
                'query_count': self._query_count,
                'total_query_time_us': self._total_query_time_us,
                'avg_query_time_us': round(avg_query_us, 2),
                'slow_query_count': self._slow_query_count,
                'slow_query_threshold_us': self._slow_query_threshold_us,
                'default_timeout_ms': self.default_timeout_ms,
            }

    def close_all(self) -> None:
        """
        Close all connections in pool

        Call this on system shutdown
        """
        try:
            if self._pool:
                self._pool.closeall()
                self._log_info("All connections closed")
        except Exception as e:
            self._log_error(f"Error closing connections: {e}")

    def ensure_indexes(self) -> Dict[str, bool]:
        """
        Create HFT-optimized indexes if they don't exist.

        These indexes support the hot queries in the trading system:
        - Status lookups (OPEN positions, pending orders)
        - Signal ID foreign key lookups
        - Date range queries (using timestamp columns directly)
        - Strategy filtering

        Call this once at startup or during deployment.

        Returns:
            Dict of index_name -> success status
        """
        # HFT-critical indexes
        indexes = [
            # =================================================================
            # POSITIONS TABLE - Hot path: get_open_positions, update_exit
            # =================================================================
            (
                "idx_positions_status",
                "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_positions_status "
                "ON positions (status) WHERE status = 'OPEN'"
            ),
            (
                "idx_positions_signal_id",
                "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_positions_signal_id "
                "ON positions (signal_id)"
            ),
            (
                "idx_positions_entry_timestamp",
                "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_positions_entry_timestamp "
                "ON positions (entry_timestamp DESC)"
            ),
            (
                "idx_positions_exit_timestamp",
                "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_positions_exit_timestamp "
                "ON positions (exit_timestamp DESC) WHERE exit_timestamp IS NOT NULL"
            ),
            (
                "idx_positions_strategy_status",
                "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_positions_strategy_status "
                "ON positions (strategy, status)"
            ),

            # =================================================================
            # ORDERS TABLE - Hot path: get_pending_orders, update_status
            # =================================================================
            (
                "idx_orders_status",
                "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_orders_status "
                "ON orders (status) WHERE status IN ('NEW', 'PENDING', 'PARTIAL')"
            ),
            (
                "idx_orders_broker_order_id",
                "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_orders_broker_order_id "
                "ON orders (broker_order_id)"
            ),
            (
                "idx_orders_signal_id",
                "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_orders_signal_id "
                "ON orders (signal_id)"
            ),
            (
                "idx_orders_created_at",
                "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_orders_created_at "
                "ON orders (created_at DESC)"
            ),
            (
                "idx_orders_filled_at",
                "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_orders_filled_at "
                "ON orders (filled_at DESC) WHERE filled_at IS NOT NULL"
            ),

            # =================================================================
            # SIGNALS TABLE - Hot path: get_pending_signals, daily queries
            # =================================================================
            (
                "idx_signals_status",
                "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_signals_status "
                "ON signals (status) WHERE status = 'PENDING'"
            ),
            (
                "idx_signals_created_at",
                "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_signals_created_at "
                "ON signals (created_at DESC)"
            ),
            (
                "idx_signals_strategy_created",
                "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_signals_strategy_created "
                "ON signals (strategy, created_at DESC)"
            ),
            (
                "idx_signals_decision",
                "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_signals_decision "
                "ON signals (decision)"
            ),
        ]

        results = {}

        for index_name, create_sql in indexes:
            try:
                # CONCURRENTLY requires autocommit mode
                conn = self._pool.getconn()
                conn.autocommit = True
                try:
                    with conn.cursor() as cur:
                        cur.execute(create_sql)
                    results[index_name] = True
                    self._log_info(f"Index ensured: {index_name}")
                finally:
                    conn.autocommit = False
                    self._pool.putconn(conn)

            except Exception as e:
                results[index_name] = False
                self._log_error(f"Failed to create index {index_name}: {e}")

        # Log summary
        success = sum(1 for v in results.values() if v)
        total = len(results)
        self._log_info(f"Index creation complete: {success}/{total} successful")

        return results

    def __repr__(self) -> str:
        return (
            f"ConnectionPool("
            f"host={self.host}, "
            f"database={self.database}, "
            f"pool_size={self.min_connections}-{self.max_connections}, "
            f"active={self._active_connections}"
            f")"
        )


# ============================================================================
# CONVENIENCE FUNCTIONS
# ============================================================================

def get_connection():
    """
    Get database connection from centralized pool

    Usage:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM positions")
    """
    pool = ConnectionPool.get_instance()
    return pool.get_connection()


def execute_query(query: str, params: Tuple = None, fetch: bool = True):
    """
    Execute database query using centralized pool

    Args:
        query: SQL query
        params: Query parameters
        fetch: Whether to fetch results

    Returns:
        Query results if fetch=True
    """
    pool = ConnectionPool.get_instance()
    return pool.execute_query(query, params, fetch)


__all__ = [
    'ConnectionPool',
    'QueryTimeout',
    'get_connection',
    'execute_query'
]
