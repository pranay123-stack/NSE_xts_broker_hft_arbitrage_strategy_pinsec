"""
Position Repository
===================
Data access layer for positions (CRUD operations)
"""

from typing import List, Optional, Dict, Any
from datetime import datetime, date
import json

import psycopg2.extras

from ..base import BaseRepository
from ..domain.models import PersistedPosition


class PositionRepository(BaseRepository):
    """
    Repository for position persistence

    Handles all CRUD operations for positions in TimescaleDB
    """

    def __init__(self, logger=None):
        """
        Initialize position repository

        Args:
            logger: Optional logger instance
        """
        super().__init__('positions', logger)

    def save(self, position: PersistedPosition) -> bool:
        """
        Save position entry to database

        Args:
            position: PersistedPosition model

        Returns:
            True if saved successfully
        """
        query = """
        INSERT INTO positions (
            signal_id, strategy, strike,
            entry_timestamp, entry_spread,
            entry_call_price, entry_put_price, entry_fut_price,
            lot_size, entry_order_ids, status
        ) VALUES (
            %(signal_id)s, %(strategy)s, %(strike)s,
            %(entry_timestamp)s, %(entry_spread)s,
            %(entry_call_price)s, %(entry_put_price)s, %(entry_fut_price)s,
            %(lot_size)s, %(entry_order_ids)s::jsonb, %(status)s
        )
        ON CONFLICT (signal_id) DO NOTHING
        RETURNING signal_id
        """

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, {
                        'signal_id': position.signal_id,
                        'strategy': position.strategy,
                        'strike': position.strike,
                        'entry_timestamp': position.entry_timestamp,
                        'entry_spread': position.entry_spread,
                        'entry_call_price': position.entry_call_price,
                        'entry_put_price': position.entry_put_price,
                        'entry_fut_price': position.entry_fut_price,
                        'lot_size': position.lot_size,
                        'entry_order_ids': json.dumps(position.entry_order_ids) if position.entry_order_ids else None,
                        'status': position.status
                    })
                    result = cur.fetchone()
                    if result:
                        self._log_info(f"Position saved: {position.signal_id}")
                    return result is not None
        except Exception as e:
            self._log_error(f"Failed to save position: {e}")
            return False

    def update_exit(self, signal_id: str, exit_data: Dict[str, Any]) -> bool:
        """
        Update position with exit details

        Args:
            signal_id: Position signal ID
            exit_data: Exit data dictionary with keys:
                - exit_spread: float
                - exit_prices: dict with 'call', 'put', 'fut'
                - realized_pnl: float
                - exit_reason: str (optional)
                - exit_timestamp: datetime (optional)
                - exit_order_ids: dict (optional)

        Returns:
            True if updated successfully
        """
        query = """
        UPDATE positions SET
            exit_timestamp = %(exit_timestamp)s,
            exit_spread = %(exit_spread)s,
            exit_call_price = %(exit_call_price)s,
            exit_put_price = %(exit_put_price)s,
            exit_fut_price = %(exit_fut_price)s,
            exit_order_ids = %(exit_order_ids)s::jsonb,
            realized_pnl = %(realized_pnl)s,
            exit_reason = %(exit_reason)s,
            status = 'CLOSED',
            updated_at = NOW()
        WHERE signal_id = %(signal_id)s
        """

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, {
                        'signal_id': signal_id,
                        'exit_timestamp': exit_data.get('exit_timestamp', datetime.now()),
                        'exit_spread': exit_data['exit_spread'],
                        'exit_call_price': exit_data['exit_prices']['call'],
                        'exit_put_price': exit_data['exit_prices']['put'],
                        'exit_fut_price': exit_data['exit_prices']['fut'],
                        'exit_order_ids': json.dumps(exit_data.get('exit_order_ids')),
                        'realized_pnl': exit_data['realized_pnl'],
                        'exit_reason': exit_data.get('exit_reason', 'MANUAL')
                    })
                    if cur.rowcount > 0:
                        self._log_info(f"Position exit updated: {signal_id}")
                    return cur.rowcount > 0
        except Exception as e:
            self._log_error(f"Failed to update position exit: {e}")
            return False

    def get_open_positions(self) -> List[PersistedPosition]:
        """Get all open positions"""
        query = """
        SELECT * FROM positions
        WHERE status = 'OPEN'
        ORDER BY entry_timestamp DESC
        """

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(query)
                    rows = cur.fetchall()
                    return [self._row_to_model(row) for row in rows]
        except Exception as e:
            self._log_error(f"Failed to get open positions: {e}")
            return []

    def get_by_signal_id(self, signal_id: str) -> Optional[PersistedPosition]:
        """Get position by signal ID"""
        query = "SELECT * FROM positions WHERE signal_id = %s"

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(query, (signal_id,))
                    row = cur.fetchone()
                    return self._row_to_model(row) if row else None
        except Exception as e:
            self._log_error(f"Failed to get position by signal_id: {e}")
            return None

    def get_daily_positions(self, trade_date: date) -> List[PersistedPosition]:
        """Get all positions for a specific date (sargable range query)"""
        from datetime import timedelta

        # Use range query instead of DATE() for index usage
        start_dt = datetime.combine(trade_date, datetime.min.time())
        end_dt = start_dt + timedelta(days=1)

        query = """
        SELECT * FROM positions
        WHERE entry_timestamp >= %s AND entry_timestamp < %s
        ORDER BY entry_timestamp
        """

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(query, (start_dt, end_dt))
                    rows = cur.fetchall()
                    return [self._row_to_model(row) for row in rows]
        except Exception as e:
            self._log_error(f"Failed to get daily positions: {e}")
            return []

    def get_closed_positions_by_date_range(
        self,
        start_date: date,
        end_date: date
    ) -> List[PersistedPosition]:
        """Get closed positions within date range (sargable range query)"""
        from datetime import timedelta

        # Use range query instead of DATE() BETWEEN for index usage
        start_dt = datetime.combine(start_date, datetime.min.time())
        end_dt = datetime.combine(end_date, datetime.min.time()) + timedelta(days=1)

        query = """
        SELECT * FROM positions
        WHERE status = 'CLOSED'
          AND exit_timestamp >= %s AND exit_timestamp < %s
        ORDER BY exit_timestamp DESC
        """

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(query, (start_dt, end_dt))
                    rows = cur.fetchall()
                    return [self._row_to_model(row) for row in rows]
        except Exception as e:
            self._log_error(f"Failed to get closed positions: {e}")
            return []

    def get_positions_by_strategy(self, strategy: str, status: str = None) -> List[PersistedPosition]:
        """Get positions by strategy"""
        if status:
            query = """
            SELECT * FROM positions
            WHERE strategy = %s AND status = %s
            ORDER BY entry_timestamp DESC
            """
            params = (strategy, status)
        else:
            query = """
            SELECT * FROM positions
            WHERE strategy = %s
            ORDER BY entry_timestamp DESC
            """
            params = (strategy,)

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(query, params)
                    rows = cur.fetchall()
                    return [self._row_to_model(row) for row in rows]
        except Exception as e:
            self._log_error(f"Failed to get positions by strategy: {e}")
            return []

    def _row_to_model(self, row: dict) -> PersistedPosition:
        """Convert database row to domain model"""
        return PersistedPosition(
            signal_id=row['signal_id'],
            strategy=row['strategy'],
            strike=row['strike'],
            entry_timestamp=row['entry_timestamp'],
            entry_spread=row['entry_spread'],
            entry_call_price=row['entry_call_price'],
            entry_put_price=row['entry_put_price'],
            entry_fut_price=row['entry_fut_price'],
            lot_size=row['lot_size'],
            entry_order_ids=row.get('entry_order_ids'),
            exit_timestamp=row.get('exit_timestamp'),
            exit_spread=row.get('exit_spread'),
            exit_call_price=row.get('exit_call_price'),
            exit_put_price=row.get('exit_put_price'),
            exit_fut_price=row.get('exit_fut_price'),
            exit_order_ids=row.get('exit_order_ids'),
            realized_pnl=row.get('realized_pnl'),
            exit_reason=row.get('exit_reason'),
            status=row['status'],
            created_at=row['created_at'],
            updated_at=row['updated_at']
        )
