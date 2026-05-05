"""Order Size Check - Single responsibility: Check order size limits."""

from .risk_result import RiskResult
from .config import RMSConfig


class OrderSizeCheck:
    """Checks order size limits."""

    def __init__(self, logger=None):
        self.logger = logger

    def check(self, order: dict) -> RiskResult:
        """Check if order size is within limits."""
        order_id = order.get("order_id")
        quantity = order.get("quantity", 0)
        price = order.get("price", 0)

        # Check quantity
        if quantity > RMSConfig.MAX_ORDER_QUANTITY:
            return RiskResult.reject(
                order_id=order_id,
                reason=f"Order quantity exceeds limit: {quantity} > {RMSConfig.MAX_ORDER_QUANTITY}",
                check_name="order_quantity"
            )

        # Check order value
        order_value = quantity * price
        if order_value > RMSConfig.MAX_ORDER_VALUE:
            return RiskResult.reject(
                order_id=order_id,
                reason=f"Order value exceeds limit: {order_value:.2f} > {RMSConfig.MAX_ORDER_VALUE:.2f}",
                check_name="order_value"
            )

        return RiskResult.approve(order_id)
