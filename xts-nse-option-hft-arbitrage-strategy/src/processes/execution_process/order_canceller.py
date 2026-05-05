"""Order Canceller - Cancel orders via XTS Interactive API.

Uses the shared XTS Interactive client through XTSInteractive wrapper.
All cancellations are applied to REAL orders on exchange.
"""

from .xts_interactive import XTSInteractive
from .execution_response import ExecutionResponse, ExecutionStatus
from .config import ExecutionConfig


class OrderCanceller:
    """Cancels orders via XTS Interactive API.

    Uses shared singleton client for real order cancellation.
    """

    def __init__(self, xts: XTSInteractive, logger=None):
        self.xts = xts
        self.logger = logger
        self.orders_cancelled = 0
        self.cancellations_failed = 0

    def cancel(self, exchange_order_id: str, order_id: str) -> ExecutionResponse:
        """Cancel order via XTS Interactive API.

        Args:
            exchange_order_id: Exchange order ID (AppOrderID)
            order_id: Internal order identifier

        Returns:
            ExecutionResponse with cancellation status
        """
        try:
            # Use XTSInteractive wrapper method
            response = self.xts.cancel_order(
                app_order_id=exchange_order_id,
                order_unique_identifier=order_id
            )

            if response and response.get("type") == "success":
                self.orders_cancelled += 1

                if self.logger:
                    self.logger.info(
                        f"[ORDER_CANCELLED] {order_id} (Exchange: {exchange_order_id})"
                    )

                return ExecutionResponse(
                    order_id=order_id,
                    status=ExecutionStatus.CANCELLED,
                    exchange_order_id=exchange_order_id,
                )

            # Cancellation failed
            error_msg = response.get("description", "Order cancellation failed")
            self.cancellations_failed += 1

            if self.logger:
                self.logger.error(f"[CANCEL_FAILED] {order_id}: {error_msg}")

            return ExecutionResponse.error(order_id, error_msg)

        except Exception as e:
            self.cancellations_failed += 1
            if self.logger:
                self.logger.error(f"[CANCEL_ERROR] {order_id}: {e}")
            return ExecutionResponse.error(order_id, str(e))

    def cancel_all(self, exchange_segment: str = "NSEFO", instrument_id: int = None) -> dict:
        """Cancel all orders for a segment/instrument.

        Args:
            exchange_segment: Exchange segment (default: NSEFO)
            instrument_id: Specific instrument ID (optional)

        Returns:
            Dict with cancellation results
        """
        try:
            client = self.xts.get_client()
            if not client:
                return {"success": False, "error": "XTS client not available"}

            response = client.cancelall_order(
                exchangeSegment=exchange_segment,
                exchangeInstrumentID=instrument_id or 0
            )

            if response and response.get("type") == "success":
                if self.logger:
                    self.logger.info(
                        f"[CANCEL_ALL] Segment: {exchange_segment}, Instrument: {instrument_id}"
                    )
                return {"success": True, "result": response.get("result")}

            error_msg = response.get("description", "Cancel all failed")
            if self.logger:
                self.logger.error(f"[CANCEL_ALL_FAILED]: {error_msg}")
            return {"success": False, "error": error_msg}

        except Exception as e:
            if self.logger:
                self.logger.error(f"[CANCEL_ALL_ERROR]: {e}")
            return {"success": False, "error": str(e)}

    def get_stats(self) -> dict:
        """Get cancellation statistics."""
        return {
            "orders_cancelled": self.orders_cancelled,
            "cancellations_failed": self.cancellations_failed,
            "success_rate": (
                self.orders_cancelled / (self.orders_cancelled + self.cancellations_failed)
                if (self.orders_cancelled + self.cancellations_failed) > 0 else 0
            )
        }
