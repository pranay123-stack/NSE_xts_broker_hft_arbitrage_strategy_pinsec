"""Multi-leg Response Publisher - Single responsibility: Publish leg execution updates."""

from src.shared.redis import HFTClient
from .config import ExecutionConfig


class MultilegResponsePublisher:
    """Publishes multi-leg execution responses to OMS."""

    def __init__(self, client: HFTClient, logger=None):
        self.client = client
        self.logger = logger

    def publish_leg_update(
        self,
        multileg_id: str,
        leg_id: str,
        status: str,
        filled_quantity: int = 0,
        filled_price: float = 0.0,
        exchange_order_id: str = "",
        rejection_reason: str = "",
    ) -> bool:
        """Publish single leg execution update.

        Args:
            multileg_id: Multi-leg order ID
            leg_id: Leg ID
            status: PLACED, FILLED, REJECTED, etc.
            filled_quantity: Quantity filled
            filled_price: Average fill price
            exchange_order_id: Exchange order ID
            rejection_reason: Rejection reason if rejected

        Returns:
            True if published successfully
        """
        try:
            response = {
                "type": "MULTILEG_LEG_UPDATE",
                "multileg_id": multileg_id,
                "leg_id": leg_id,
                "status": status,
                "filled_quantity": filled_quantity,
                "filled_price": filled_price,
                "exchange_order_id": exchange_order_id,
                "rejection_reason": rejection_reason,
            }

            self.client.publish(
                stream=ExecutionConfig.STREAM_EXECUTION_RESPONSES,
                data=response
            )

            if self.logger:
                self.logger.debug(
                    f"Published leg update: {leg_id} -> {status}"
                )

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Failed to publish leg update: {e}")
            return False

    def publish_placement_result(
        self,
        multileg_id: str,
        leg_id: str,
        success: bool,
        exchange_order_id: str = "",
        rejection_reason: str = "",
    ) -> bool:
        """Publish leg placement result (placed or immediate rejection).

        Args:
            multileg_id: Multi-leg order ID
            leg_id: Leg ID
            success: True if order placed successfully
            exchange_order_id: Exchange order ID if success
            rejection_reason: Rejection reason if failed

        Returns:
            True if published successfully
        """
        if success:
            return self.publish_leg_update(
                multileg_id=multileg_id,
                leg_id=leg_id,
                status="PLACED",
                exchange_order_id=exchange_order_id,
            )
        else:
            return self.publish_leg_update(
                multileg_id=multileg_id,
                leg_id=leg_id,
                status="REJECTED",
                rejection_reason=rejection_reason,
            )
