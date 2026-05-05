"""
Signal Repository
=================
Data access layer for signals (CRUD operations)
"""

from typing import List, Optional
from datetime import datetime, date

import psycopg2.extras

from ..base import BaseRepository
from ..domain.models import PersistedSignal


class SignalRepository(BaseRepository):
    """Repository for signal persistence"""

    def __init__(self, logger=None):
        super().__init__('signals', logger)

    def save(self, signal: PersistedSignal) -> bool:
        """Save signal to database"""
        query = """
        INSERT INTO signals (
            signal_id, signal_type, strategy, strike, call_ltp, put_ltp, fut_ltp,
            spread, decision, reason, status, oms_status, created_at, processed_at
        ) VALUES (
            %(signal_id)s, %(signal_type)s, %(strategy)s, %(strike)s, %(call_ltp)s,
            %(put_ltp)s, %(fut_ltp)s, %(spread)s, %(decision)s, %(reason)s,
            %(status)s, %(oms_status)s, %(created_at)s, %(processed_at)s
        )
        RETURNING signal_id
        """

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, signal.to_dict())
                    result = cur.fetchone()
                    if result:
                        self._log_info(f"Signal saved: {signal.signal_id}")
                    return result is not None
        except Exception as e:
            self._log_error(f"Failed to save signal: {e}")
            return False

    def update_status(self, signal_id: str, status: str, oms_status: str = None) -> bool:
        """Update signal status"""
        query = """
        UPDATE signals SET
            status = %(status)s,
            oms_status = %(oms_status)s,
            processed_at = %(processed_at)s
        WHERE signal_id = %(signal_id)s
        """

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, {
                        'signal_id': signal_id,
                        'status': status,
                        'oms_status': oms_status,
                        'processed_at': datetime.now()
                    })
                    return cur.rowcount > 0
        except Exception as e:
            self._log_error(f"Failed to update signal status: {e}")
            return False

    def get_by_signal_id(self, signal_id: str) -> Optional[PersistedSignal]:
        """Get signal by ID"""
        query = "SELECT * FROM signals WHERE signal_id = %s"

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(query, (signal_id,))
                    row = cur.fetchone()
                    return PersistedSignal.from_dict(dict(row)) if row else None
        except Exception as e:
            self._log_error(f"Failed to get signal: {e}")
            return None

    def get_daily_signals(self, trade_date: date) -> List[PersistedSignal]:
        """Get signals for a specific date (sargable range query)"""
        from datetime import timedelta

        # Use range query instead of DATE() for index usage
        start_dt = datetime.combine(trade_date, datetime.min.time())
        end_dt = start_dt + timedelta(days=1)

        query = """
        SELECT * FROM signals
        WHERE created_at >= %s AND created_at < %s
        ORDER BY created_at
        """

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(query, (start_dt, end_dt))
                    rows = cur.fetchall()
                    return [PersistedSignal.from_dict(dict(row)) for row in rows]
        except Exception as e:
            self._log_error(f"Failed to get daily signals: {e}")
            return []

    def get_signals_by_strategy(self, strategy: str, trade_date: date = None) -> List[PersistedSignal]:
        """Get signals by strategy (sargable range query when date provided)"""
        from datetime import timedelta

        if trade_date:
            # Use range query instead of DATE() for index usage
            start_dt = datetime.combine(trade_date, datetime.min.time())
            end_dt = start_dt + timedelta(days=1)

            query = """
            SELECT * FROM signals
            WHERE strategy = %s AND created_at >= %s AND created_at < %s
            ORDER BY created_at DESC
            """
            params = (strategy, start_dt, end_dt)
        else:
            query = """
            SELECT * FROM signals
            WHERE strategy = %s
            ORDER BY created_at DESC
            LIMIT 100
            """
            params = (strategy,)

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(query, params)
                    rows = cur.fetchall()
                    return [PersistedSignal.from_dict(dict(row)) for row in rows]
        except Exception as e:
            self._log_error(f"Failed to get signals by strategy: {e}")
            return []

    def get_pending_signals(self) -> List[PersistedSignal]:
        """Get all pending signals"""
        query = """
        SELECT * FROM signals
        WHERE status = 'PENDING'
        ORDER BY created_at DESC
        """

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(query)
                    rows = cur.fetchall()
                    return [PersistedSignal.from_dict(dict(row)) for row in rows]
        except Exception as e:
            self._log_error(f"Failed to get pending signals: {e}")
            return []

    def get_signals_by_decision(self, decision: str, trade_date: date = None) -> List[PersistedSignal]:
        """Get signals by decision type (ENTER, EXIT, HOLD, REJECT) - sargable range query"""
        from datetime import timedelta

        if trade_date:
            # Use range query instead of DATE() for index usage
            start_dt = datetime.combine(trade_date, datetime.min.time())
            end_dt = start_dt + timedelta(days=1)

            query = """
            SELECT * FROM signals
            WHERE decision = %s AND created_at >= %s AND created_at < %s
            ORDER BY created_at DESC
            """
            params = (decision, start_dt, end_dt)
        else:
            query = """
            SELECT * FROM signals
            WHERE decision = %s
            ORDER BY created_at DESC
            LIMIT 100
            """
            params = (decision,)

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(query, params)
                    rows = cur.fetchall()
                    return [PersistedSignal.from_dict(dict(row)) for row in rows]
        except Exception as e:
            self._log_error(f"Failed to get signals by decision: {e}")
            return []
