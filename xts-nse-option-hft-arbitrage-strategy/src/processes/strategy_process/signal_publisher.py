"""Signal Publisher - Single responsibility: Publish signals to Redis."""

from src.shared.redis import HFTClient
from .signal import Signal
from .config import StrategyConfig


class SignalPublisher:
    """Publishes signals to Redis stream."""

    def __init__(self, client: HFTClient, logger=None):
        self.client = client
        self.logger = logger
        self.signals_published = 0

    def publish(self, signal: Signal) -> bool:
        """Publish signal to OMS."""
        try:
            self.client.publish(
                stream=StrategyConfig.STREAM_SIGNALS,
                data=signal.to_dict()
            )
            self.signals_published += 1

            if self.logger:
                self.logger.info(
                    f"Signal published: {signal.signal_type.value} "
                    f"{signal.side.value} {signal.quantity} @ {signal.price}"
                )

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Signal publish failed: {e}")
            return False

    def get_stats(self) -> dict:
        return {"signals_published": self.signals_published}
