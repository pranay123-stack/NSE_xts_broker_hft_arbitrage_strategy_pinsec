"""
Order Repository
================
Data access layer for orders (CRUD operations)
"""

from typing import List, Optional
from datetime import datetime, date

import psycopg2.extras

from ..base import BaseRepository
from ..domain.models import PersistedOrder


class OrderRepository(BaseRepository):
    """Repository for order persistence"""

    def __init__(self, logger=None):
        super().__init__('orders', logger)

    def save(self, order: PersistedOrder) -> bool:
        """Save order to database"""
        query = """
        INSERT INTO orders (
            order_id, broker_order_id, signal_id, symbol, exchange_segment,
            order_type, side, quantity, price, status, filled_quantity,
            average_price, strategy, leg_type, leg_index, created_at, filled_at,
            submission_latency_us, fill_latency_us, slippage
        ) VALUES (
            %(order_id)s, %(broker_order_id)s, %(signal_id)s, %(symbol)s, %(exchange_segment)s,
            %(order_type)s, %(side)s, %(quantity)s, %(price)s, %(status)s, %(filled_quantity)s,
            %(average_price)s, %(strategy)s, %(leg_type)s, %(leg_index)s, %(created_at)s, %(filled_at)s,
            %(submission_latency_us)s, %(fill_latency_us)s, %(slippage)s
        )
        RETURNING id
        """

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, order.to_dict())
                    result = cur.fetchone()
                    if result:
                        self._log_info(f"Order saved: {order.order_id}")
                    return result is not None
        except Exception as e:
            self._log_error(f"Failed to save order: {e}")
            return False

    def update_status(
        self,
        broker_order_id: str,
        status: str,
        filled_quantity: int = 0,
        average_price: float = None
    ) -> bool:
        """Update order status"""
        query = """
        UPDATE orders SET
            status = %(status)s,
            filled_quantity = %(filled_quantity)s,
            average_price = %(average_price)s,
            filled_at = %(filled_at)s,
            updated_at = NOW()
        WHERE broker_order_id = %(broker_order_id)s
        """

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, {
                        'broker_order_id': broker_order_id,
                        'status': status,
                        'filled_quantity': filled_quantity,
                        'average_price': average_price,
                        'filled_at': datetime.now() if status == 'FILLED' else None
                    })
                    return cur.rowcount > 0
        except Exception as e:
            self._log_error(f"Failed to update order status: {e}")
            return False

    def get_by_order_id(self, order_id: str) -> Optional[PersistedOrder]:
        """Get order by internal order ID"""
        query = "SELECT * FROM orders WHERE order_id = %s"

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(query, (order_id,))
                    row = cur.fetchone()
                    return PersistedOrder.from_dict(dict(row)) if row else None
        except Exception as e:
            self._log_error(f"Failed to get order: {e}")
            return None

    def get_by_broker_order_id(self, broker_order_id: str) -> Optional[PersistedOrder]:
        """Get order by broker order ID"""
        query = "SELECT * FROM orders WHERE broker_order_id = %s"

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(query, (broker_order_id,))
                    row = cur.fetchone()
                    return PersistedOrder.from_dict(dict(row)) if row else None
        except Exception as e:
            self._log_error(f"Failed to get order by broker_order_id: {e}")
            return None

    def get_by_signal_id(self, signal_id: str) -> List[PersistedOrder]:
        """Get all orders for a signal"""
        query = """
        SELECT * FROM orders
        WHERE signal_id = %s
        ORDER BY created_at DESC
        """

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(query, (signal_id,))
                    rows = cur.fetchall()
                    return [PersistedOrder.from_dict(dict(row)) for row in rows]
        except Exception as e:
            self._log_error(f"Failed to get orders by signal_id: {e}")
            return []

    def get_filled_orders_by_date(self, trade_date: date) -> List[PersistedOrder]:
        """Get filled orders for a specific date (sargable range query)"""
        from datetime import timedelta

        # Use range query instead of DATE() for index usage
        start_dt = datetime.combine(trade_date, datetime.min.time())
        end_dt = start_dt + timedelta(days=1)

        query = """
        SELECT * FROM orders
        WHERE status = 'FILLED' AND filled_at >= %s AND filled_at < %s
        ORDER BY filled_at
        """

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(query, (start_dt, end_dt))
                    rows = cur.fetchall()
                    return [PersistedOrder.from_dict(dict(row)) for row in rows]
        except Exception as e:
            self._log_error(f"Failed to get filled orders: {e}")
            return []

    def get_pending_orders(self) -> List[PersistedOrder]:
        """Get all pending orders"""
        query = """
        SELECT * FROM orders
        WHERE status IN ('NEW', 'PENDING', 'PARTIAL')
        ORDER BY created_at DESC
        """

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(query)
                    rows = cur.fetchall()
                    return [PersistedOrder.from_dict(dict(row)) for row in rows]
        except Exception as e:
            self._log_error(f"Failed to get pending orders: {e}")
            return []

    def get_daily_orders(self, trade_date: date) -> List[PersistedOrder]:
        """Get all orders for a specific date (sargable range query)"""
        from datetime import timedelta

        # Use range query instead of DATE() for index usage
        start_dt = datetime.combine(trade_date, datetime.min.time())
        end_dt = start_dt + timedelta(days=1)

        query = """
        SELECT * FROM orders
        WHERE created_at >= %s AND created_at < %s
        ORDER BY created_at
        """

        try:
            with self.pool.get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(query, (start_dt, end_dt))
                    rows = cur.fetchall()
                    return [PersistedOrder.from_dict(dict(row)) for row in rows]
        except Exception as e:
            self._log_error(f"Failed to get daily orders: {e}")
            return []
