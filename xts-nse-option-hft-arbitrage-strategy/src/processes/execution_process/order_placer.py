"""Order Placer - Places orders via XTS Interactive API.

Uses the shared XTS Interactive client through XTSInteractive wrapper.
All orders are placed as REAL orders - no paper trading.
"""

from typing import Optional
from .xts_interactive import XTSInteractive
from .execution_response import ExecutionResponse, ExecutionStatus
from .config import ExecutionConfig


class OrderPlacer:
    """Places orders via XTS Interactive API.

    Uses shared singleton client for real order execution.
    """

    def __init__(self, xts: XTSInteractive, logger=None):
        self.xts = xts
        self.logger = logger
        self.orders_placed = 0
        self.orders_failed = 0

    def place(self, order: dict) -> ExecutionResponse:
        """Place order via XTS Interactive API.

        Args:
            order: Order dict containing:
                - order_id: Unique order identifier
                - instrument_id: Exchange instrument ID
                - side: BUY or SELL
                - quantity: Order quantity
                - price: Limit price (0 for market)
                - order_type: MARKET, LIMIT, etc.

        Returns:
            ExecutionResponse with status and exchange order ID
        """
        order_id = order.get("order_id")

        try:
            # Build XTS order request
            order_request = {
                "exchangeSegment": order.get("exchange_segment", "NSEFO"),
                "exchangeInstrumentID": order.get("instrument_id"),
                "productType": order.get("product_type", ExecutionConfig.PRODUCT_TYPE),
                "orderType": order.get("order_type", ExecutionConfig.ORDER_TYPE),
                "orderSide": order.get("side"),
                "timeInForce": order.get("time_in_force", ExecutionConfig.TIME_IN_FORCE),
                "disclosedQuantity": order.get("disclosed_quantity", 0),
                "orderQuantity": order.get("quantity"),
                "limitPrice": order.get("price", 0),
                "stopPrice": order.get("stop_price", 0),
                "orderUniqueIdentifier": order_id,
            }

            # Place via XTS client
            response = self.xts.place_order(order_request)

            if response and response.get("type") == "success":
                result = response.get("result", {})
                exchange_order_id = str(result.get("AppOrderID", ""))

                self.orders_placed += 1

                if self.logger:
                    self.logger.info(
                        f"[ORDER_PLACED] {order_id} -> Exchange: {exchange_order_id} | "
                        f"{order.get('side')} {order.get('quantity')} @ {order.get('price')}"
                    )

                # Return PLACED status (fill will come via WebSocket)
                return ExecutionResponse(
                    order_id=order_id,
                    status=ExecutionStatus.PLACED,
                    exchange_order_id=exchange_order_id,
                )

            # API error or rejection
            error_msg = response.get("description", "Order placement failed")
            self.orders_failed += 1

            if self.logger:
                self.logger.error(f"[ORDER_REJECTED] {order_id}: {error_msg}")

            return ExecutionResponse.rejected(order_id, error_msg)

        except Exception as e:
            self.orders_failed += 1
            if self.logger:
                self.logger.error(f"[ORDER_ERROR] {order_id}: {e}")
            return ExecutionResponse.error(order_id, str(e))

    def place_market_order(
        self,
        order_id: str,
        instrument_id: int,
        side: str,
        quantity: int,
        exchange_segment: str = "NSEFO"
    ) -> ExecutionResponse:
        """Place market order (convenience method).

        Args:
            order_id: Unique order identifier
            instrument_id: Exchange instrument ID
            side: BUY or SELL
            quantity: Order quantity
            exchange_segment: Exchange segment (default: NSEFO)

        Returns:
            ExecutionResponse
        """
        order = {
            "order_id": order_id,
            "instrument_id": instrument_id,
            "side": side,
            "quantity": quantity,
            "price": 0,
            "order_type": "MARKET",
            "exchange_segment": exchange_segment,
        }
        return self.place(order)

    def place_limit_order(
        self,
        order_id: str,
        instrument_id: int,
        side: str,
        quantity: int,
        price: float,
        exchange_segment: str = "NSEFO"
    ) -> ExecutionResponse:
        """Place limit order (convenience method).

        Args:
            order_id: Unique order identifier
            instrument_id: Exchange instrument ID
            side: BUY or SELL
            quantity: Order quantity
            price: Limit price
            exchange_segment: Exchange segment (default: NSEFO)

        Returns:
            ExecutionResponse
        """
        order = {
            "order_id": order_id,
            "instrument_id": instrument_id,
            "side": side,
            "quantity": quantity,
            "price": price,
            "order_type": "LIMIT",
            "exchange_segment": exchange_segment,
        }
        return self.place(order)

    def get_stats(self) -> dict:
        """Get placement statistics."""
        return {
            "orders_placed": self.orders_placed,
            "orders_failed": self.orders_failed,
            "success_rate": (
                self.orders_placed / (self.orders_placed + self.orders_failed)
                if (self.orders_placed + self.orders_failed) > 0 else 0
            )
        }
