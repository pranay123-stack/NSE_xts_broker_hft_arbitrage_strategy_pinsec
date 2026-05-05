"""
P&L Repository
==============
Data access layer for P&L queries
"""

from typing import List, Optional
from datetime import date

import psycopg2.extras

from ..base import BaseRepository
from ..domain.models import PnLSummary


class PnLRepository(BaseRepository):
    """Repository for P&L queries"""

    def __init__(self, logger=None):
        super().__init__('daily_pnl_summary', logger)

    def get_daily_pnl(self, trade_date: date, strategy: str = None) -> Optional[PnLSummary]:
        """Get daily P&L summary"""
        if strategy:
            query = """
            SELECT * FROM daily_pnl_summary
            WHERE trade_date = %s AND strategy = %s
            """
            params = (trade_date, strategy)
        else:
            query = """
            SELECT
                trade_date,
                'ALL' as strategy,
                SUM(total_trades) as total_trades,
                SUM(winning_trades) as winning_trades,
                SUM(losing_trades) as losing_trades,
                SUM(total_pnl) as total_pnl,
                AVG(avg_pnl) as avg_pnl,
                MAX(max_profit) as max_profit,
                MIN(max_loss) as max_loss,
                AVG(pnl_stddev) as pnl_stddev,
                AVG(avg_holding_time_seconds) as avg_holding_time_seconds
            FROM daily_pnl_summary
            WHERE trade_date = %s
            GROUP BY trade_date
            """
            params = (trade_date,)

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(query, params)
                    row = cur.fetchone()
                    return PnLSummary.from_dict(dict(row)) if row else None
        except Exception as e:
            self._log_error(f"Failed to get daily P&L: {e}")
            return None

    def get_pnl_by_date_range(
        self,
        start_date: date,
        end_date: date,
        strategy: str = None
    ) -> List[PnLSummary]:
        """Get P&L summary for date range"""
        if strategy:
            query = """
            SELECT * FROM daily_pnl_summary
            WHERE trade_date BETWEEN %s AND %s AND strategy = %s
            ORDER BY trade_date DESC
            """
            params = (start_date, end_date, strategy)
        else:
            query = """
            SELECT * FROM daily_pnl_summary
            WHERE trade_date BETWEEN %s AND %s
            ORDER BY trade_date DESC
            """
            params = (start_date, end_date)

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(query, params)
                    rows = cur.fetchall()
                    return [PnLSummary.from_dict(dict(row)) for row in rows]
        except Exception as e:
            self._log_error(f"Failed to get P&L by date range: {e}")
            return []

    def get_cumulative_pnl(
        self,
        start_date: date,
        end_date: date,
        strategy: str = None
    ) -> float:
        """Get cumulative P&L for period"""
        if strategy:
            query = """
            SELECT COALESCE(SUM(total_pnl), 0) as cumulative_pnl
            FROM daily_pnl_summary
            WHERE trade_date BETWEEN %s AND %s AND strategy = %s
            """
            params = (start_date, end_date, strategy)
        else:
            query = """
            SELECT COALESCE(SUM(total_pnl), 0) as cumulative_pnl
            FROM daily_pnl_summary
            WHERE trade_date BETWEEN %s AND %s
            """
            params = (start_date, end_date)

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, params)
                    result = cur.fetchone()
                    return float(result[0]) if result else 0.0
        except Exception as e:
            self._log_error(f"Failed to get cumulative P&L: {e}")
            return 0.0

    def get_monthly_pnl(self, year: int, month: int, strategy: str = None) -> Optional[PnLSummary]:
        """Get monthly P&L summary"""
        if strategy:
            query = """
            SELECT
                DATE_TRUNC('month', trade_date)::date as trade_date,
                strategy,
                SUM(total_trades) as total_trades,
                SUM(winning_trades) as winning_trades,
                SUM(losing_trades) as losing_trades,
                SUM(total_pnl) as total_pnl,
                AVG(avg_pnl) as avg_pnl,
                MAX(max_profit) as max_profit,
                MIN(max_loss) as max_loss,
                AVG(pnl_stddev) as pnl_stddev,
                AVG(avg_holding_time_seconds) as avg_holding_time_seconds
            FROM daily_pnl_summary
            WHERE EXTRACT(YEAR FROM trade_date) = %s
              AND EXTRACT(MONTH FROM trade_date) = %s
              AND strategy = %s
            GROUP BY DATE_TRUNC('month', trade_date), strategy
            """
            params = (year, month, strategy)
        else:
            query = """
            SELECT
                DATE_TRUNC('month', trade_date)::date as trade_date,
                'ALL' as strategy,
                SUM(total_trades) as total_trades,
                SUM(winning_trades) as winning_trades,
                SUM(losing_trades) as losing_trades,
                SUM(total_pnl) as total_pnl,
                AVG(avg_pnl) as avg_pnl,
                MAX(max_profit) as max_profit,
                MIN(max_loss) as max_loss,
                AVG(pnl_stddev) as pnl_stddev,
                AVG(avg_holding_time_seconds) as avg_holding_time_seconds
            FROM daily_pnl_summary
            WHERE EXTRACT(YEAR FROM trade_date) = %s
              AND EXTRACT(MONTH FROM trade_date) = %s
            GROUP BY DATE_TRUNC('month', trade_date)
            """
            params = (year, month)

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(query, params)
                    row = cur.fetchone()
                    return PnLSummary.from_dict(dict(row)) if row else None
        except Exception as e:
            self._log_error(f"Failed to get monthly P&L: {e}")
            return None

    def get_win_rate(self, start_date: date, end_date: date, strategy: str = None) -> float:
        """Get win rate for period"""
        if strategy:
            query = """
            SELECT
                CASE WHEN SUM(total_trades) > 0
                     THEN (SUM(winning_trades)::float / SUM(total_trades)) * 100
                     ELSE 0
                END as win_rate
            FROM daily_pnl_summary
            WHERE trade_date BETWEEN %s AND %s AND strategy = %s
            """
            params = (start_date, end_date, strategy)
        else:
            query = """
            SELECT
                CASE WHEN SUM(total_trades) > 0
                     THEN (SUM(winning_trades)::float / SUM(total_trades)) * 100
                     ELSE 0
                END as win_rate
            FROM daily_pnl_summary
            WHERE trade_date BETWEEN %s AND %s
            """
            params = (start_date, end_date)

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, params)
                    result = cur.fetchone()
                    return float(result[0]) if result else 0.0
        except Exception as e:
            self._log_error(f"Failed to get win rate: {e}")
            return 0.0

    def refresh_materialized_view(self) -> bool:
        """Refresh the daily P&L materialized view"""
        query = "REFRESH MATERIALIZED VIEW CONCURRENTLY daily_pnl_summary"

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query)
                    self._log_info("Materialized view refreshed")
                    return True
        except Exception as e:
            self._log_error(f"Failed to refresh materialized view: {e}")
            return False
