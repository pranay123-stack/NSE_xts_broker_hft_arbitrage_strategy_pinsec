"""DB Persister - Single responsibility: Save positions to TimescaleDB.

Implements graceful degradation - system continues without DB if unavailable.
"""

from typing import Dict, Optional, Tuple
from datetime import date
from .position import Position

# Optional TimescaleDB (graceful degradation if unavailable)
try:
    from src.shared.database import ConnectionPool
    TIMESCALE_AVAILABLE = True
except ImportError:
    ConnectionPool = None
    TIMESCALE_AVAILABLE = False


class DBPersister:
    """Persists positions to TimescaleDB with graceful degradation.

    If TimescaleDB is unavailable:
    - save() and save_batch() silently succeed
    - load_open_positions() returns empty dict
    - is_new_trading_day() returns (True, None)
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
                    self.logger.info("[DB] TimescaleDB connected - positions will be persisted")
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

    def save(self, position: Position) -> bool:
        """Save position to database (graceful degradation if unavailable)."""
        if not self.db_available:
            return True  # Graceful degradation - pretend success

        try:
            pool = self._get_pool()
            if not pool:
                return True

            query = """
                INSERT INTO positions (
                    position_id, instrument_id, side, quantity,
                    entry_price, current_price, realized_pnl, unrealized_pnl,
                    status, strategy_id, created_at, updated_at, closed_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    to_timestamp(%s/1000), to_timestamp(%s/1000),
                    CASE WHEN %s IS NOT NULL THEN to_timestamp(%s/1000) ELSE NULL END
                )
                ON CONFLICT (position_id) DO UPDATE SET
                    quantity = EXCLUDED.quantity,
                    current_price = EXCLUDED.current_price,
                    realized_pnl = EXCLUDED.realized_pnl,
                    unrealized_pnl = EXCLUDED.unrealized_pnl,
                    status = EXCLUDED.status,
                    updated_at = EXCLUDED.updated_at,
                    closed_at = EXCLUDED.closed_at
            """

            params = (
                position.position_id,
                position.instrument_id,
                position.side,
                position.quantity,
                position.entry_price,
                position.current_price,
                position.realized_pnl,
                position.unrealized_pnl,
                position.status.value,
                position.strategy_id,
                position.created_at,
                position.updated_at,
                position.closed_at,
                position.closed_at,
            )

            pool.execute_query(query, params, fetch=False)
            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Position save failed: {e}")
            return False

    def save_batch(self, positions: Dict[str, Position]) -> int:
        """Save multiple positions."""
        if not self.db_available:
            return len(positions)  # Graceful degradation

        saved = 0
        for position in positions.values():
            if self.save(position):
                saved += 1
        return saved

    def load_open_positions(self) -> Dict[str, Position]:
        """Load open positions from database.

        Returns empty dict if database unavailable (graceful degradation).
        """
        if not self.db_available:
            if self.logger:
                self.logger.info("[DB] DB unavailable - no positions to recover (will start fresh)")
            return {}

        try:
            pool = self._get_pool()
            if not pool:
                return {}

            query = """
                SELECT * FROM positions
                WHERE status != 'CLOSED'
                ORDER BY created_at DESC
            """

            rows = pool.execute_query_dict(query)
            positions = {}

            for row in rows:
                position = Position(
                    position_id=row["position_id"],
                    instrument_id=row["instrument_id"],
                    side=row["side"],
                    quantity=row["quantity"],
                    entry_price=float(row["entry_price"]),
                    current_price=float(row["current_price"]),
                    realized_pnl=float(row["realized_pnl"]),
                    unrealized_pnl=float(row["unrealized_pnl"]),
                    status=row["status"],
                    strategy_id=row["strategy_id"],
                    created_at=int(row["created_at"].timestamp() * 1000),
                    updated_at=int(row["updated_at"].timestamp() * 1000),
                    closed_at=int(row["closed_at"].timestamp() * 1000) if row["closed_at"] else None,
                )
                positions[position.position_id] = position

            if self.logger:
                self.logger.info(f"Loaded {len(positions)} open positions")

            return positions

        except Exception as e:
            if self.logger:
                self.logger.error(f"Position load failed: {e}")
            return {}

    def get_last_update_date(self) -> Optional[date]:
        """Get the last date positions were updated."""
        if not self.db_available:
            return None

        try:
            pool = self._get_pool()
            if not pool:
                return None

            query = """
                SELECT DATE(updated_at) as last_date
                FROM positions
                ORDER BY updated_at DESC
                LIMIT 1
            """

            rows = pool.execute_query_dict(query)
            if rows:
                return rows[0]["last_date"]
            return None

        except Exception as e:
            if self.logger:
                self.logger.error(f"Get last update date failed: {e}")
            return None

    def is_new_trading_day(self) -> Tuple[bool, Optional[date]]:
        """Check if today is a new trading day.

        Returns:
            (is_new_day, last_trade_date)

        If DB unavailable, returns (True, None) - treat as new day.
        """
        if not self.db_available:
            return True, None

        last_date = self.get_last_update_date()
        today = date.today()

        if last_date is None:
            return True, None

        if last_date < today:
            return True, last_date

        return False, last_date

    def reset_daily_pnl_for_positions(self) -> int:
        """Reset unrealized P&L for all open positions (new day).

        For carry forward, we keep positions but reset daily unrealized P&L.
        The entry_price stays the same (original entry).
        """
        if not self.db_available:
            return 0

        try:
            pool = self._get_pool()
            if not pool:
                return 0

            # Reset unrealized P&L to 0 for new day calculation
            query = """
                UPDATE positions
                SET unrealized_pnl = 0, updated_at = NOW()
                WHERE status != 'CLOSED'
            """

            pool.execute_query(query, fetch=False)

            # Count affected
            count_query = """
                SELECT COUNT(*) as cnt FROM positions WHERE status != 'CLOSED'
            """
            rows = pool.execute_query_dict(count_query)
            return rows[0]["cnt"] if rows else 0

        except Exception as e:
            if self.logger:
                self.logger.error(f"Reset daily P&L failed: {e}")
            return 0

    def get_previous_day_pnl(self, trade_date: date) -> Dict:
        """Get P&L summary for a specific date."""
        if not self.db_available:
            return {"realized_pnl": 0.0, "unrealized_pnl": 0.0}

        try:
            pool = self._get_pool()
            if not pool:
                return {"realized_pnl": 0.0, "unrealized_pnl": 0.0}

            query = """
                SELECT
                    SUM(realized_pnl) as total_realized,
                    SUM(unrealized_pnl) as total_unrealized
                FROM positions
                WHERE DATE(updated_at) = %s
            """

            rows = pool.execute_query_dict(query, (trade_date,))
            if rows and rows[0]["total_realized"] is not None:
                return {
                    "realized_pnl": float(rows[0]["total_realized"]),
                    "unrealized_pnl": float(rows[0]["total_unrealized"] or 0),
                }
            return {"realized_pnl": 0.0, "unrealized_pnl": 0.0}

        except Exception as e:
            if self.logger:
                self.logger.error(f"Get previous day P&L failed: {e}")
            return {"realized_pnl": 0.0, "unrealized_pnl": 0.0}
