"""Price Service - Single responsibility: Get live prices from Redis cache."""

from typing import Optional, Dict
from src.shared.redis import HFTClient


class PriceService:
    """Gets live prices from Redis tick cache."""

    def __init__(self, client: HFTClient, logger=None):
        self.client = client
        self.logger = logger

    def get_price(self, instrument_id: int) -> Optional[float]:
        """Get latest price for instrument.

        Returns:
            LTP (last traded price) or None if not available
        """
        try:
            tick = self.client.get_tick(instrument_id)
            if tick:
                return float(tick.get("ltp", 0))
            return None

        except Exception as e:
            if self.logger:
                self.logger.error(f"Get price failed for {instrument_id}: {e}")
            return None

    def get_bid_ask(self, instrument_id: int) -> Optional[Dict[str, float]]:
        """Get bid/ask prices for instrument.

        Returns:
            Dict with bid, ask, ltp or None
        """
        try:
            tick = self.client.get_tick(instrument_id)
            if tick:
                return {
                    "bid": float(tick.get("bid", 0)),
                    "ask": float(tick.get("ask", 0)),
                    "ltp": float(tick.get("ltp", 0)),
                }
            return None

        except Exception as e:
            if self.logger:
                self.logger.error(f"Get bid/ask failed for {instrument_id}: {e}")
            return None

    def calculate_order_value(
        self,
        instrument_id: int,
        quantity: int,
        side: str,
        price: Optional[float] = None
    ) -> Optional[float]:
        """Calculate order value using live price.

        Args:
            instrument_id: Instrument ID
            quantity: Order quantity
            side: BUY or SELL
            price: Order price (uses market price if None)

        Returns:
            Order value or None if price unavailable
        """
        if price is None:
            prices = self.get_bid_ask(instrument_id)
            if not prices:
                return None

            # Use ask for BUY, bid for SELL (worst case)
            if side == "BUY":
                price = prices["ask"] if prices["ask"] > 0 else prices["ltp"]
            else:
                price = prices["bid"] if prices["bid"] > 0 else prices["ltp"]

        if price <= 0:
            return None

        return price * quantity

    def is_price_available(self, instrument_id: int) -> bool:
        """Check if price is available for instrument."""
        tick = self.client.get_tick(instrument_id)
        return tick is not None and float(tick.get("ltp", 0)) > 0

    def get_prices_batch(self, instrument_ids: list) -> Dict[int, float]:
        """Get prices for multiple instruments.

        Returns:
            Dict of instrument_id -> ltp
        """
        result = {}
        for inst_id in instrument_ids:
            price = self.get_price(inst_id)
            if price is not None:
                result[inst_id] = price
        return result
