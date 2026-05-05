"""DB Persister - Single responsibility: Save orders to TimescaleDB.

Implements graceful degradation - system continues without DB if unavailable.
"""

from typing import Dict, List, Optional
from .order import Order, OrderStatus

# Optional TimescaleDB (graceful degradation if unavailable)
try:
    from src.shared.database import ConnectionPool
    TIMESCALE_AVAILABLE = True
except ImportError:
    ConnectionPool = None
    TIMESCALE_AVAILABLE = False


class DBPersister:
    """Persists orders to TimescaleDB with graceful degradation.

    If TimescaleDB is unavailable:
    - save() and save_batch() silently succeed (return True)
    - load_pending_orders() returns empty dict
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
                    self.logger.info("[DB] TimescaleDB connected - orders will be persisted")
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

    def save(self, order: Order) -> bool:
        """Save order to database (graceful degradation if unavailable)."""
        if not self.db_available:
            return True  # Graceful degradation - pretend success

        try:
            pool = self._get_pool()
            if not pool:
                return True  # Graceful degradation

            query = """
                INSERT INTO orders (
                    order_id, signal_id, instrument_id, side, quantity,
                    price, order_type, status, strategy_id, created_at,
                    filled_quantity, filled_price, exchange_order_id,
                    position_id, rejection_reason
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    to_timestamp(%s/1000), %s, %s, %s, %s, %s
                )
                ON CONFLICT (order_id) DO UPDATE SET
                    status = EXCLUDED.status,
                    filled_quantity = EXCLUDED.filled_quantity,
                    filled_price = EXCLUDED.filled_price,
                    exchange_order_id = EXCLUDED.exchange_order_id,
                    rejection_reason = EXCLUDED.rejection_reason,
                    updated_at = NOW()
            """

            params = (
                order.order_id,
                order.signal_id,
                order.instrument_id,
                order.side.value,
                order.quantity,
                order.price,
                order.order_type.value,
                order.status.value,
                order.strategy_id,
                order.created_at,
                order.filled_quantity,
                order.filled_price,
                order.exchange_order_id,
                order.position_id,
                order.rejection_reason,
            )

            pool.execute_query(query, params, fetch=False)
            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Order save failed: {e}")
            return False

    def save_batch(self, orders: Dict[str, Order]) -> int:
        """Save multiple orders."""
        saved = 0
        for order in orders.values():
            if self.save(order):
                saved += 1
        return saved

    def load_pending_orders(self) -> Dict[str, Order]:
        """Load pending orders from database (for crash recovery).

        Returns empty dict if database unavailable (graceful degradation).
        """
        if not self.db_available:
            if self.logger:
                self.logger.info("[DB] DB unavailable - no orders to recover (will start fresh)")
            return {}

        try:
            pool = self._get_pool()
            if not pool:
                return {}

            query = """
                SELECT * FROM orders
                WHERE status IN ('PENDING', 'RISK_PENDING', 'EXECUTION_PENDING')
                ORDER BY created_at DESC
            """

            rows = pool.execute_query_dict(query)
            orders = {}

            for row in rows:
                order = Order(
                    order_id=row["order_id"],
                    signal_id=row["signal_id"],
                    instrument_id=row["instrument_id"],
                    side=row["side"],
                    quantity=row["quantity"],
                    price=float(row["price"]),
                    order_type=row["order_type"],
                    status=OrderStatus(row["status"]),
                    strategy_id=row["strategy_id"],
                    created_at=int(row["created_at"].timestamp() * 1000),
                    filled_quantity=row.get("filled_quantity", 0),
                    filled_price=float(row.get("filled_price", 0)),
                    exchange_order_id=row.get("exchange_order_id"),
                    position_id=row.get("position_id"),
                    rejection_reason=row.get("rejection_reason"),
                )
                orders[order.order_id] = order

            if self.logger:
                self.logger.info(f"Loaded {len(orders)} pending orders")

            return orders

        except Exception as e:
            if self.logger:
                self.logger.error(f"Order load failed: {e}")
            return {}

    def get_orders_by_status(self, status: OrderStatus) -> List[Order]:
        """Get orders by status."""
        try:
            pool = self._get_pool()

            query = """
                SELECT * FROM orders
                WHERE status = %s
                ORDER BY created_at DESC
            """

            rows = pool.execute_query_dict(query, (status.value,))
            return [self._row_to_order(row) for row in rows]

        except Exception as e:
            if self.logger:
                self.logger.error(f"Get orders failed: {e}")
            return []

    def get_orders_by_strategy(self, strategy_id: str, limit: int = 100) -> List[Order]:
        """Get recent orders for a strategy."""
        try:
            pool = self._get_pool()

            query = """
                SELECT * FROM orders
                WHERE strategy_id = %s
                ORDER BY created_at DESC
                LIMIT %s
            """

            rows = pool.execute_query_dict(query, (strategy_id, limit))
            return [self._row_to_order(row) for row in rows]

        except Exception as e:
            if self.logger:
                self.logger.error(f"Get orders by strategy failed: {e}")
            return []

    def get_daily_stats(self) -> Dict:
        """Get daily order statistics."""
        try:
            pool = self._get_pool()

            query = """
                SELECT
                    COUNT(*) as total_orders,
                    COUNT(CASE WHEN status = 'FILLED' THEN 1 END) as filled,
                    COUNT(CASE WHEN status = 'REJECTED' THEN 1 END) as rejected,
                    COUNT(CASE WHEN status = 'RISK_REJECTED' THEN 1 END) as risk_rejected
                FROM orders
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

    def _row_to_order(self, row: dict) -> Order:
        """Convert database row to Order object."""
        return Order(
            order_id=row["order_id"],
            signal_id=row["signal_id"],
            instrument_id=row["instrument_id"],
            side=row["side"],
            quantity=row["quantity"],
            price=float(row["price"]),
            order_type=row["order_type"],
            status=OrderStatus(row["status"]),
            strategy_id=row["strategy_id"],
            created_at=int(row["created_at"].timestamp() * 1000),
            filled_quantity=row.get("filled_quantity", 0),
            filled_price=float(row.get("filled_price", 0)),
            exchange_order_id=row.get("exchange_order_id"),
            position_id=row.get("position_id"),
            rejection_reason=row.get("rejection_reason"),
        )
