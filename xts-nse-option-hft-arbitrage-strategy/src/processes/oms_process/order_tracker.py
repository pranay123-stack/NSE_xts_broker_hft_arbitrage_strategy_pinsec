"""Order Tracker - Single responsibility: Track order states."""

from typing import Dict, Optional, List
from .order import Order, OrderStatus


class OrderTracker:
    """Tracks order lifecycle."""

    def __init__(self, logger=None):
        self.logger = logger
        self._orders: Dict[str, Order] = {}
        self._by_signal: Dict[str, str] = {}  # signal_id -> order_id

    def add(self, order: Order) -> None:
        """Add order to tracker."""
        self._orders[order.order_id] = order
        self._by_signal[order.signal_id] = order.order_id

    def get(self, order_id: str) -> Optional[Order]:
        """Get order by ID."""
        return self._orders.get(order_id)

    def get_by_signal(self, signal_id: str) -> Optional[Order]:
        """Get order by signal ID."""
        order_id = self._by_signal.get(signal_id)
        return self._orders.get(order_id) if order_id else None

    def get_by_exchange_order_id(self, exchange_order_id: str) -> Optional[Order]:
        """Get order by XTS exchange order ID."""
        for order in self._orders.values():
            if order.exchange_order_id == exchange_order_id:
                return order
        return None

    def update_status(self, order_id: str, status: OrderStatus, **kwargs) -> Optional[Order]:
        """Update order status."""
        order = self._orders.get(order_id)
        if not order:
            return None

        # Create new order with updated status (immutable pattern)
        updated = Order(
            order_id=order.order_id,
            signal_id=order.signal_id,
            instrument_id=order.instrument_id,
            side=order.side,
            quantity=order.quantity,
            price=order.price,
            order_type=order.order_type,
            status=status,
            strategy_id=order.strategy_id,
            created_at=order.created_at,
            filled_quantity=kwargs.get("filled_quantity", order.filled_quantity),
            filled_price=kwargs.get("filled_price", order.filled_price),
            exchange_order_id=kwargs.get("exchange_order_id", order.exchange_order_id),
            position_id=order.position_id,
            rejection_reason=kwargs.get("rejection_reason", order.rejection_reason),
        )

        self._orders[order_id] = updated
        return updated

    def get_by_status(self, status: OrderStatus) -> List[Order]:
        """Get orders by status."""
        return [o for o in self._orders.values() if o.status == status]

    def get_pending_risk(self) -> List[Order]:
        """Get orders pending risk approval."""
        return self.get_by_status(OrderStatus.RISK_PENDING)

    def get_pending_execution(self) -> List[Order]:
        """Get orders pending execution."""
        return self.get_by_status(OrderStatus.EXECUTION_PENDING)

    def remove(self, order_id: str) -> None:
        """Remove order from tracker."""
        order = self._orders.pop(order_id, None)
        if order:
            self._by_signal.pop(order.signal_id, None)

    def get_all(self) -> Dict[str, Order]:
        """Get all orders."""
        return self._orders.copy()

    def get_stats(self) -> dict:
        """Get tracker statistics."""
        status_counts = {}
        for order in self._orders.values():
            status = order.status.value
            status_counts[status] = status_counts.get(status, 0) + 1

        return {
            "total_orders": len(self._orders),
            "by_status": status_counts,
        }
