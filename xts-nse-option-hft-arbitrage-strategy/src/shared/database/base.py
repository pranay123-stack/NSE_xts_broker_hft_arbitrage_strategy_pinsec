"""
Base Repository Pattern
=======================
Base class for all repositories providing common database operations.

Following the Repository Pattern:
- Encapsulates data access logic
- Provides clean interface to components
- Abstracts database implementation
- Single place for query optimization

HFT Optimizations:
- Multi-value INSERT for batch operations
- COPY protocol for bulk loads
- Per-query timeout support
- Query timing integration
"""

import time
from typing import List, Dict, Any, Optional, Tuple
from abc import ABC, abstractmethod
from datetime import datetime
from io import StringIO

from .connection import ConnectionPool, QueryTimeout
from src.shared.error_management import (
    DatabaseException,
    DatabaseConnectionException,
    DatabaseQueryException,
    log_exception,
)


class BaseRepository(ABC):
    """
    Base repository class

    Provides common database operations:
    - CRUD methods
    - Query execution
    - Transaction management
    - Error handling

    All repositories inherit from this.

    Usage:
        class PositionRepository(BaseRepository):
            def __init__(self, logger=None):
                super().__init__('positions', logger)

            def create_table(self):
                # Implementation
                pass
    """

    def __init__(self, table_name: str, logger=None):
        """
        Initialize base repository

        Args:
            table_name: Database table name
            logger: Logger instance
        """
        self.table_name = table_name
        self.logger = logger
        self._pool = None

    @property
    def pool(self) -> ConnectionPool:
        """Lazy load connection pool"""
        if self._pool is None:
            self._pool = ConnectionPool.get_instance()
        return self._pool

    def _log_error(self, message: str) -> None:
        """Log error message"""
        if self.logger:
            self.logger.error(message)

    def _log_info(self, message: str) -> None:
        """Log info message"""
        if self.logger:
            self.logger.info(message)

    # ========================================================================
    # CRUD OPERATIONS
    # ========================================================================

    def insert(self, data: Dict[str, Any]) -> Optional[int]:
        """
        Insert record into table

        Args:
            data: Dict of column: value pairs

        Returns:
            Inserted row ID (if table has RETURNING id)

        Usage:
            repo.insert({
                'symbol': 'NIFTY',
                'side': 'BUY',
                'quantity': 100
            })
        """
        columns = ', '.join(data.keys())
        placeholders = ', '.join(['%s'] * len(data))
        values = tuple(data.values())

        query = f"""
            INSERT INTO {self.table_name} ({columns})
            VALUES ({placeholders})
            RETURNING id
        """

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, values)
                    result = cur.fetchone()
                    return result[0] if result else None

        except Exception as e:
            self._log_error(f"Insert failed: {e}")
            raise DatabaseQueryException(
                query=f"INSERT INTO {self.table_name}",
                error=str(e),
                message=f"Insert failed: {e}"
            )

    def insert_many(self, records: List[Dict[str, Any]], timeout_ms: int = None) -> int:
        """
        Bulk insert records with HFT optimization

        Uses tiered strategy:
        - 1-2 records: Single INSERT
        - 3-50 records: Multi-value INSERT (fastest for small batches)
        - 50+ records: execute_batch with page_size

        Args:
            records: List of dicts
            timeout_ms: Optional query timeout

        Returns:
            Number of rows inserted

        Usage:
            repo.insert_many([
                {'symbol': 'NIFTY', 'price': 100},
                {'symbol': 'BANKNIFTY', 'price': 200}
            ])
        """
        if not records:
            return 0

        timeout_ms = timeout_ms or QueryTimeout.BATCH_OPERATION
        record_count = len(records)

        try:
            # Strategy selection based on batch size
            if record_count <= 2:
                # Single inserts for tiny batches
                for record in records:
                    self.insert(record)
                return record_count

            elif record_count <= 50:
                # Multi-value INSERT for small batches (fastest)
                return self._insert_multi_value(records, timeout_ms)

            else:
                # execute_batch for large batches with optimal page_size
                return self._insert_batch(records, timeout_ms)

        except Exception as e:
            self._log_error(f"Bulk insert failed: {e}")
            raise DatabaseQueryException(
                query=f"INSERT INTO {self.table_name} (bulk)",
                error=str(e),
                message=f"Bulk insert failed: {e}"
            )

    def _insert_multi_value(self, records: List[Dict[str, Any]], timeout_ms: int) -> int:
        """
        Multi-value INSERT - fastest for small batches (3-50 records)

        Generates: INSERT INTO table (cols) VALUES (...), (...), (...)
        Single query = single network round-trip
        """
        columns = list(records[0].keys())
        columns_str = ', '.join(columns)

        # Build multi-value placeholder
        single_placeholder = '(' + ', '.join(['%s'] * len(columns)) + ')'
        all_placeholders = ', '.join([single_placeholder] * len(records))

        query = f"""
            INSERT INTO {self.table_name} ({columns_str})
            VALUES {all_placeholders}
        """

        # Flatten all values into single tuple
        values = []
        for record in records:
            values.extend(record[col] for col in columns)

        with self.pool.get_connection(timeout_ms=timeout_ms) as conn:
            with conn.cursor() as cur:
                cur.execute(query, tuple(values))
                return len(records)

    def _insert_batch(self, records: List[Dict[str, Any]], timeout_ms: int) -> int:
        """
        execute_batch for large batches (50+ records)

        Uses optimized page_size for network efficiency
        """
        from psycopg2.extras import execute_batch

        columns = ', '.join(records[0].keys())
        placeholders = ', '.join(['%s'] * len(records[0]))

        query = f"""
            INSERT INTO {self.table_name} ({columns})
            VALUES ({placeholders})
        """

        with self.pool.get_connection(timeout_ms=timeout_ms) as conn:
            with conn.cursor() as cur:
                values = [tuple(r.values()) for r in records]
                # page_size=100 is optimal for most cases
                execute_batch(cur, query, values, page_size=100)
                return len(records)

    def insert_copy(self, records: List[Dict[str, Any]], timeout_ms: int = None) -> int:
        """
        COPY protocol for maximum throughput (1000+ records)

        Uses PostgreSQL COPY protocol - fastest possible bulk load
        Best for EOD processing, historical data loads

        Args:
            records: List of dicts
            timeout_ms: Optional query timeout

        Returns:
            Number of rows inserted
        """
        if not records:
            return 0

        timeout_ms = timeout_ms or QueryTimeout.BATCH_OPERATION
        columns = list(records[0].keys())

        # Build CSV-like data in memory
        buffer = StringIO()
        for record in records:
            row = '\t'.join(
                str(record.get(col, '\\N')) if record.get(col) is not None else '\\N'
                for col in columns
            )
            buffer.write(row + '\n')

        buffer.seek(0)

        try:
            with self.pool.get_connection(timeout_ms=timeout_ms) as conn:
                with conn.cursor() as cur:
                    cur.copy_from(
                        buffer,
                        self.table_name,
                        columns=columns,
                        null='\\N'
                    )
                    return len(records)

        except Exception as e:
            self._log_error(f"COPY insert failed: {e}")
            raise DatabaseQueryException(
                query=f"COPY INTO {self.table_name}",
                error=str(e),
                message=f"COPY insert failed: {e}"
            )

    def find_by_id(self, record_id: int) -> Optional[Dict[str, Any]]:
        """
        Find record by ID

        Args:
            record_id: Record ID

        Returns:
            Dict of row data or None
        """
        query = f"SELECT * FROM {self.table_name} WHERE id = %s"

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, (record_id,))
                    row = cur.fetchone()

                    if row:
                        columns = [desc[0] for desc in cur.description]
                        return dict(zip(columns, row))
                    return None

        except Exception as e:
            self._log_error(f"Find by ID failed: {e}")
            raise DatabaseQueryException(
                query=f"SELECT FROM {self.table_name} WHERE id=...",
                error=str(e),
                message=f"Find by ID failed: {e}"
            )

    def find_by(self, **filters) -> List[Dict[str, Any]]:
        """
        Find records by filters

        Args:
            **filters: Column filters (e.g., symbol='NIFTY', side='BUY')

        Returns:
            List of matching records

        Usage:
            records = repo.find_by(symbol='NIFTY', side='BUY')
        """
        if not filters:
            return self.find_all()

        conditions = ' AND '.join([f"{k} = %s" for k in filters.keys()])
        values = tuple(filters.values())

        query = f"SELECT * FROM {self.table_name} WHERE {conditions}"

        return self._execute_select(query, values)

    def find_all(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        Find all records

        Args:
            limit: Optional limit

        Returns:
            List of all records
        """
        query = f"SELECT * FROM {self.table_name}"

        if limit:
            query += f" LIMIT {limit}"

        return self._execute_select(query)

    def update(self, record_id: int, data: Dict[str, Any]) -> bool:
        """
        Update record by ID

        Args:
            record_id: Record ID
            data: Dict of columns to update

        Returns:
            True if updated, False if not found

        Usage:
            repo.update(123, {'quantity': 200, 'price': 150})
        """
        if not data:
            return False

        set_clause = ', '.join([f"{k} = %s" for k in data.keys()])
        values = tuple(list(data.values()) + [record_id])

        query = f"""
            UPDATE {self.table_name}
            SET {set_clause}
            WHERE id = %s
        """

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, values)
                    return cur.rowcount > 0

        except Exception as e:
            self._log_error(f"Update failed: {e}")
            raise DatabaseQueryException(
                query=f"UPDATE {self.table_name}",
                error=str(e),
                message=f"Update failed: {e}"
            )

    def update_by(self, filters: Dict[str, Any], data: Dict[str, Any]) -> int:
        """
        Update records matching filters

        Args:
            filters: Column filters to match
            data: Dict of columns to update

        Returns:
            Number of rows updated

        Usage:
            repo.update_by({'status': 'OPEN'}, {'status': 'CLOSED'})
        """
        if not data or not filters:
            return 0

        set_clause = ', '.join([f"{k} = %s" for k in data.keys()])
        where_clause = ' AND '.join([f"{k} = %s" for k in filters.keys()])
        values = tuple(list(data.values()) + list(filters.values()))

        query = f"""
            UPDATE {self.table_name}
            SET {set_clause}
            WHERE {where_clause}
        """

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, values)
                    return cur.rowcount

        except Exception as e:
            self._log_error(f"Update by filters failed: {e}")
            raise DatabaseQueryException(
                query=f"UPDATE {self.table_name} WHERE ...",
                error=str(e),
                message=f"Update by filters failed: {e}"
            )

    def delete(self, record_id: int) -> bool:
        """
        Delete record by ID

        Args:
            record_id: Record ID

        Returns:
            True if deleted, False if not found
        """
        query = f"DELETE FROM {self.table_name} WHERE id = %s"

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, (record_id,))
                    return cur.rowcount > 0

        except Exception as e:
            self._log_error(f"Delete failed: {e}")
            raise DatabaseQueryException(
                query=f"DELETE FROM {self.table_name}",
                error=str(e),
                message=f"Delete failed: {e}"
            )

    def count(self, **filters) -> int:
        """
        Count records

        Args:
            **filters: Optional filters

        Returns:
            Record count
        """
        if filters:
            conditions = ' AND '.join([f"{k} = %s" for k in filters.keys()])
            values = tuple(filters.values())
            query = f"SELECT COUNT(*) FROM {self.table_name} WHERE {conditions}"
        else:
            query = f"SELECT COUNT(*) FROM {self.table_name}"
            values = None

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, values)
                    return cur.fetchone()[0]

        except Exception as e:
            self._log_error(f"Count failed: {e}")
            raise DatabaseQueryException(
                query=f"SELECT COUNT(*) FROM {self.table_name}",
                error=str(e),
                message=f"Count failed: {e}"
            )

    def exists(self, **filters) -> bool:
        """
        Check if record exists

        Args:
            **filters: Column filters

        Returns:
            True if exists
        """
        return self.count(**filters) > 0

    # ========================================================================
    # QUERY HELPERS
    # ========================================================================

    def _execute_select(
        self,
        query: str,
        params: Optional[Tuple] = None
    ) -> List[Dict[str, Any]]:
        """
        Execute SELECT query and return results as dicts

        Args:
            query: SQL query
            params: Query parameters

        Returns:
            List of dicts
        """
        try:
            with self.pool.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, params)
                    rows = cur.fetchall()

                    if not rows:
                        return []

                    columns = [desc[0] for desc in cur.description]
                    return [dict(zip(columns, row)) for row in rows]

        except Exception as e:
            self._log_error(f"Select query failed: {e}")
            raise DatabaseQueryException(
                query=query[:100] if len(query) > 100 else query,
                error=str(e),
                message=f"Select query failed: {e}"
            )

    def execute_raw(
        self,
        query: str,
        params: Optional[Tuple] = None,
        fetch: bool = True
    ) -> Optional[List[Dict[str, Any]]]:
        """
        Execute raw SQL query

        Args:
            query: SQL query
            params: Query parameters
            fetch: Whether to fetch results

        Returns:
            Query results if fetch=True

        Usage:
            results = repo.execute_raw(
                "SELECT * FROM orders WHERE created_at > %s",
                (datetime.now(),)
            )
        """
        if fetch:
            return self._execute_select(query, params)

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, params)
                    return None

        except Exception as e:
            self._log_error(f"Raw query failed: {e}")
            raise DatabaseQueryException(
                query=query[:100] if len(query) > 100 else query,
                error=str(e),
                message=f"Raw query failed: {e}"
            )


__all__ = ['BaseRepository']
