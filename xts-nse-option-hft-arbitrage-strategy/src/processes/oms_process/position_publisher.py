"""Position Publisher - Single responsibility: Publish to Position Manager."""

from src.shared.redis import HFTClient
from .order import Order
from .config import OMSConfig


class PositionPublisher:
    """Publishes position updates to Position Manager."""

    def __init__(self, client: HFTClient, logger=None):
        self.client = client
        self.logger = logger
        self.updates_published = 0

    def publish(self, order: Order) -> bool:
        """Publish filled order to Position Manager."""
        try:
            self.client.publish(
                stream=OMSConfig.STREAM_POSITION_UPDATES,
                data={
                    "order_id": order.order_id,
                    "instrument_id": order.instrument_id,
                    "side": order.side.value,
                    "quantity": order.filled_quantity,
                    "price": order.filled_price,
                    "status": order.status.value,
                    "strategy_id": order.strategy_id,
                    "exchange_order_id": order.exchange_order_id,
                    "position_id": order.position_id,
                }
            )
            self.updates_published += 1

            if self.logger:
                self.logger.debug(f"Position update published: {order.order_id}")

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Position publish failed: {e}")
            return False

    def get_stats(self) -> dict:
        return {"updates_published": self.updates_published}
