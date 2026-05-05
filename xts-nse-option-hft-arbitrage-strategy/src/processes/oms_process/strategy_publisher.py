"""Strategy Publisher - Single responsibility: Publish updates to Strategy."""

from src.shared.redis import HFTClient
from .order import Order
from .config import OMSConfig


class StrategyPublisher:
    """Publishes order updates to Strategy."""

    def __init__(self, client: HFTClient, logger=None):
        self.client = client
        self.logger = logger
        self.updates_published = 0

    def publish(self, order: Order) -> bool:
        """Publish order update to Strategy."""
        try:
            self.client.publish(
                stream=OMSConfig.STREAM_STRATEGY_UPDATES,
                data={
                    "order_id": order.order_id,
                    "signal_id": order.signal_id,
                    "instrument_id": order.instrument_id,
                    "side": order.side.value,
                    "quantity": order.quantity,
                    "filled_quantity": order.filled_quantity,
                    "filled_price": order.filled_price,
                    "status": order.status.value,
                    "strategy_id": order.strategy_id,
                    "position_id": order.position_id,
                    "rejection_reason": order.rejection_reason,
                }
            )
            self.updates_published += 1

            if self.logger:
                self.logger.debug(f"Strategy update published: {order.order_id}")

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Strategy publish failed: {e}")
            return False

    def get_stats(self) -> dict:
        return {"updates_published": self.updates_published}
