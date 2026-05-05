"""DB Persister - Single responsibility: Save risk state to TimescaleDB.

Implements graceful degradation - system continues without DB if unavailable.
"""

from typing import Dict, Optional, Tuple
from datetime import date

# Optional TimescaleDB (graceful degradation if unavailable)
try:
    from src.shared.database import ConnectionPool
    TIMESCALE_AVAILABLE = True
except ImportError:
    ConnectionPool = None
    TIMESCALE_AVAILABLE = False


class DBPersister:
    """Persists risk state to TimescaleDB with graceful degradation.

    If TimescaleDB is unavailable:
    - save_daily_pnl() and save_risk_breach() silently succeed
    - load_daily_pnl() returns default zeros
    - load_position_totals() returns empty dict
    - All operations are non-blocking
    """

    def __init__(self, logger=None):
        self.logger = logger
        self._pool: Optional['ConnectionPool'] = None
        self._db_available: Optional[bool] = None  # Lazy check

    @property
    def db_available(self) -> bool:
        """Check if database is available (lazy, cached)."""
        if self._db_available is None:
            self._db_available = self._check_db_available()
        return self._db_available

    def _check_db_available(self) -> bool:
        """Check if database connection is available."""
        if not TIMESCALE_AVAILABLE:
            if self.logger:
                self.logger.warning("[DB] TimescaleDB module not available - graceful degradation mode")
            return False

        try:
            pool = self._get_pool()
            if pool and pool.health_check():
                if self.logger:
                    self.logger.info("[DB] TimescaleDB connected - risk state will be persisted")
                return True
        except Exception as e:
            if self.logger:
                self.logger.warning(f"[DB] TimescaleDB unavailable: {e} - graceful degradation mode")
        return False

    def _get_pool(self) -> Optional['ConnectionPool']:
        """Lazy load connection pool."""
        if not TIMESCALE_AVAILABLE:
            return None
        if self._pool is None:
            try:
                self._pool = ConnectionPool.get_instance()
            except Exception as e:
                if self.logger:
                    self.logger.warning(f"[DB] Failed to get connection pool: {e}")
                return None
        return self._pool

    def save_daily_pnl(self, daily_pnl: float, realized_pnl: float) -> bool:
        """Save daily P&L snapshot (graceful degradation if unavailable)."""
        if not self.db_available:
            return True  # Graceful degradation - pretend success

        try:
            pool = self._get_pool()
            if not pool:
                return True

            query = """
                INSERT INTO risk_daily_pnl (
                    trade_date, daily_pnl, realized_pnl, updated_at
                ) VALUES (
                    CURRENT_DATE, %s, %s, NOW()
                )
                ON CONFLICT (trade_date) DO UPDATE SET
                    daily_pnl = EXCLUDED.daily_pnl,
                    realized_pnl = EXCLUDED.realized_pnl,
                    updated_at = NOW()
            """

            pool.execute_query(query, (daily_pnl, realized_pnl), fetch=False)
            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Save daily P&L failed: {e}")
            return False

    def save_risk_breach(
        self,
        order_id: str,
        check_name: str,
        reason: str,
        limit_value: float,
        actual_value: float
    ) -> bool:
        """Save risk breach event (graceful degradation if unavailable)."""
        if not self.db_available:
            return True  # Graceful degradation - pretend success

        try:
            pool = self._get_pool()
            if not pool:
                return True

            query = """
                INSERT INTO risk_breaches (
                    order_id, check_name, reason, limit_value, actual_value, created_at
                ) VALUES (
                    %s, %s, %s, %s, %s, NOW()
                )
            """

            pool.execute_query(
                query,
                (order_id, check_name, reason, limit_value, actual_value),
                fetch=False
            )
            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Save risk breach failed: {e}")
            return False

    def load_daily_pnl(self) -> Dict:
        """Load today's P&L from database.

        Returns default zeros if database unavailable (graceful degradation).
        """
        if not self.db_available:
            if self.logger:
                self.logger.info("[DB] DB unavailable - using default P&L (will start fresh)")
            return {"daily_pnl": 0.0, "realized_pnl": 0.0}

        try:
            pool = self._get_pool()
            if not pool:
                return {"daily_pnl": 0.0, "realized_pnl": 0.0}

            query = """
                SELECT daily_pnl, realized_pnl
                FROM risk_daily_pnl
                WHERE trade_date = CURRENT_DATE
            """

            rows = pool.execute_query_dict(query)
            if rows:
                return {
                    "daily_pnl": float(rows[0].get("daily_pnl", 0)),
                    "realized_pnl": float(rows[0].get("realized_pnl", 0)),
                }
            return {"daily_pnl": 0.0, "realized_pnl": 0.0}

        except Exception as e:
            if self.logger:
                self.logger.error(f"Load daily P&L failed: {e}")
            return {"daily_pnl": 0.0, "realized_pnl": 0.0}

    def load_position_totals(self) -> Dict[int, int]:
        """Load current position totals by instrument.

        Returns empty dict if database unavailable (graceful degradation).
        """
        if not self.db_available:
            return {}

        try:
            pool = self._get_pool()
            if not pool:
                return {}

            query = """
                SELECT instrument_id, SUM(
                    CASE WHEN side = 'BUY' THEN quantity ELSE -quantity END
                ) as net_quantity
                FROM positions
                WHERE status != 'CLOSED'
                GROUP BY instrument_id
            """

            rows = pool.execute_query_dict(query)
            positions = {}
            for row in rows:
                positions[int(row["instrument_id"])] = int(row["net_quantity"])

            return positions

        except Exception as e:
            if self.logger:
                self.logger.error(f"Load position totals failed: {e}")
            return {}

    def get_daily_stats(self) -> Dict:
        """Get daily risk statistics.

        Returns empty dict if database unavailable (graceful degradation).
        """
        if not self.db_available:
            return {}

        try:
            pool = self._get_pool()
            if not pool:
                return {}

            query = """
                SELECT
                    COUNT(*) as total_breaches,
                    COUNT(DISTINCT check_name) as unique_checks
                FROM risk_breaches
                WHERE created_at >= CURRENT_DATE
            """

            rows = pool.execute_query_dict(query)
            if rows:
                return dict(rows[0])
            return {}

        except Exception as e:
            if self.logger:
                self.logger.error(f"Get daily stats failed: {e}")
            return {}

    def get_breaches_by_check(self, check_name: str, limit: int = 100) -> list:
        """Get recent breaches for a specific check.

        Returns empty list if database unavailable (graceful degradation).
        """
        if not self.db_available:
            return []

        try:
            pool = self._get_pool()
            if not pool:
                return []

            query = """
                SELECT *
                FROM risk_breaches
                WHERE check_name = %s
                ORDER BY created_at DESC
                LIMIT %s
            """

            return pool.execute_query_dict(query, (check_name, limit))

        except Exception as e:
            if self.logger:
                self.logger.error(f"Get breaches failed: {e}")
            return []

    def get_last_trade_date(self) -> Optional[date]:
        """Get the last trade date we have P&L for.

        Returns None if database unavailable (graceful degradation).
        """
        if not self.db_available:
            return None

        try:
            pool = self._get_pool()
            if not pool:
                return None

            query = """
                SELECT trade_date
                FROM risk_daily_pnl
                ORDER BY trade_date DESC
                LIMIT 1
            """

            rows = pool.execute_query_dict(query)
            if rows:
                return rows[0]["trade_date"]
            return None

        except Exception as e:
            if self.logger:
                self.logger.error(f"Get last trade date failed: {e}")
            return None

    def is_new_trading_day(self) -> Tuple[bool, Optional[date]]:
        """Check if today is a new trading day.

        Returns:
            (is_new_day, last_trade_date)

        If DB unavailable, returns (True, None) - treat as new day.
        """
        if not self.db_available:
            return True, None

        last_date = self.get_last_trade_date()
        today = date.today()

        if last_date is None:
            # First day ever
            return True, None

        if last_date < today:
            # New trading day
            return True, last_date

        # Same day (recovery scenario)
        return False, last_date

    def save_eod_summary(self, trade_date: date, daily_pnl: float, realized_pnl: float) -> bool:
        """Save end-of-day summary (graceful degradation if unavailable)."""
        if not self.db_available:
            return True  # Graceful degradation - pretend success

        try:
            pool = self._get_pool()
            if not pool:
                return True

            query = """
                UPDATE risk_daily_pnl
                SET daily_pnl = %s, realized_pnl = %s, updated_at = NOW()
                WHERE trade_date = %s
            """

            pool.execute_query(query, (daily_pnl, realized_pnl, trade_date), fetch=False)
            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Save EOD summary failed: {e}")
            return False
