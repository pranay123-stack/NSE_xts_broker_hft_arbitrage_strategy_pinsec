"""Order Modifier - Modify orders via XTS Interactive API.

Uses the shared XTS Interactive client through XTSInteractive wrapper.
All modifications are applied to REAL orders on exchange.
"""

from .xts_interactive import XTSInteractive
from .execution_response import ExecutionResponse, ExecutionStatus
from .config import ExecutionConfig


class OrderModifier:
    """Modifies orders via XTS Interactive API.

    Uses shared singleton client for real order modification.
    """

    def __init__(self, xts: XTSInteractive, logger=None):
        self.xts = xts
        self.logger = logger
        self.orders_modified = 0
        self.modifications_failed = 0

    def modify(
        self,
        exchange_order_id: str,
        order_id: str,
        new_price: float = None,
        new_quantity: int = None,
        new_order_type: str = None,
        new_product_type: str = None
    ) -> ExecutionResponse:
        """Modify order via XTS Interactive API.

        Args:
            exchange_order_id: Exchange order ID (AppOrderID)
            order_id: Internal order identifier
            new_price: New limit price (optional)
            new_quantity: New order quantity (optional)
            new_order_type: New order type (optional)
            new_product_type: New product type (optional)

        Returns:
            ExecutionResponse with modification status
        """
        try:
            # Use XTSInteractive wrapper method
            response = self.xts.modify_order(
                app_order_id=exchange_order_id,
                modified_order_quantity=new_quantity,
                modified_limit_price=new_price,
                modified_stop_price=None,
                modified_order_type=new_order_type or ExecutionConfig.ORDER_TYPE,
                modified_product_type=new_product_type or ExecutionConfig.PRODUCT_TYPE,
                order_unique_identifier=order_id
            )

            if response and response.get("type") == "success":
                self.orders_modified += 1

                if self.logger:
                    self.logger.info(
                        f"[ORDER_MODIFIED] {order_id} (Exchange: {exchange_order_id}) | "
                        f"Price: {new_price}, Qty: {new_quantity}"
                    )

                return ExecutionResponse(
                    order_id=order_id,
                    status=ExecutionStatus.PLACED,  # Modification successful, awaiting fill
                    exchange_order_id=exchange_order_id,
                )

            # Modification failed
            error_msg = response.get("description", "Order modification failed")
            self.modifications_failed += 1

            if self.logger:
                self.logger.error(f"[MODIFY_FAILED] {order_id}: {error_msg}")

            return ExecutionResponse.error(order_id, error_msg)

        except Exception as e:
            self.modifications_failed += 1
            if self.logger:
                self.logger.error(f"[MODIFY_ERROR] {order_id}: {e}")
            return ExecutionResponse.error(order_id, str(e))

    def modify_price(
        self,
        exchange_order_id: str,
        order_id: str,
        new_price: float
    ) -> ExecutionResponse:
        """Modify order price only (convenience method)."""
        return self.modify(
            exchange_order_id=exchange_order_id,
            order_id=order_id,
            new_price=new_price
        )

    def modify_quantity(
        self,
        exchange_order_id: str,
        order_id: str,
        new_quantity: int
    ) -> ExecutionResponse:
        """Modify order quantity only (convenience method)."""
        return self.modify(
            exchange_order_id=exchange_order_id,
            order_id=order_id,
            new_quantity=new_quantity
        )

    def get_stats(self) -> dict:
        """Get modification statistics."""
        return {
            "orders_modified": self.orders_modified,
            "modifications_failed": self.modifications_failed,
            "success_rate": (
                self.orders_modified / (self.orders_modified + self.modifications_failed)
                if (self.orders_modified + self.modifications_failed) > 0 else 0
            )
        }
