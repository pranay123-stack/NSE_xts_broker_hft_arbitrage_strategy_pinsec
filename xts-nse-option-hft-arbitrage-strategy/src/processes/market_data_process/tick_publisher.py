"""Tick Publisher - Single responsibility: Publish ticks to Redis."""

from src.shared.redis import HFTClient
from .tick import Tick
from .config import MarketDataConfig


class TickPublisher:
    """Publishes ticks to Redis stream."""

    def __init__(self, client: HFTClient, logger=None):
        self.client = client
        self.logger = logger
        self.ticks_published = 0
        self.last_logged_ltp = {}  # Track last logged LTP for smart logging

    def publish(self, tick: Tick) -> bool:
        """Publish single tick to Redis stream and cache latest price."""
        try:
            tick_data = tick.to_dict()

            # Publish to stream for Strategy consumption
            self.client.publish(
                stream=MarketDataConfig.STREAM_TICKS,
                data=tick_data
            )

            # Cache latest tick for OMS/Execution price lookup
            self.client.cache_tick(tick.instrument_id, tick_data)

            self.ticks_published += 1

            # Log tick to console (smart logging - only on price change)
            self._log_tick(tick)

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Tick publish failed: {e}")
            return False

    def _log_tick(self, tick: Tick) -> None:
        """Log tick to console with smart filtering."""
        last_ltp = self.last_logged_ltp.get(tick.instrument_id, 0)

        # Log every 1 point change or first tick
        if last_ltp == 0 or abs(tick.ltp - last_ltp) >= 1.0:
            self.last_logged_ltp[tick.instrument_id] = tick.ltp

            if self.logger:
                self.logger.info(
                    f"[SEND -> xts:ticks] [ID: {tick.instrument_id} | LTP: {tick.ltp:.2f} | Vol: {tick.volume}]"
                )

    def get_stats(self) -> dict:
        return {"ticks_published": self.ticks_published}
