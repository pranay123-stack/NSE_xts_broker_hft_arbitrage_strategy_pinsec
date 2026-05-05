"""Price Service - Single responsibility: Get live prices from Redis cache."""

from typing import Optional, Dict
from src.shared.redis import HFTClient


class PriceService:
    """Gets live prices from Redis tick cache for execution validation."""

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

    def validate_order_price(
        self,
        instrument_id: int,
        order_price: float,
        side: str,
        max_deviation_pct: float = 5.0
    ) -> tuple[bool, str]:
        """Validate order price against market price.

        Args:
            instrument_id: Instrument ID
            order_price: Proposed order price
            side: BUY or SELL
            max_deviation_pct: Max allowed deviation from market (default 5%)

        Returns:
            (is_valid, reason)
        """
        prices = self.get_bid_ask(instrument_id)
        if not prices:
            return True, "No market price available - allowing order"

        ltp = prices["ltp"]
        if ltp <= 0:
            return True, "No LTP available - allowing order"

        deviation = abs(order_price - ltp) / ltp * 100

        if deviation > max_deviation_pct:
            return False, f"Price deviation {deviation:.2f}% exceeds {max_deviation_pct}% limit"

        return True, "Price within acceptable range"

    def get_best_price(self, instrument_id: int, side: str) -> Optional[float]:
        """Get best execution price for side.

        Args:
            instrument_id: Instrument ID
            side: BUY or SELL

        Returns:
            Best price (ask for BUY, bid for SELL) or LTP if unavailable
        """
        prices = self.get_bid_ask(instrument_id)
        if not prices:
            return None

        if side == "BUY":
            price = prices["ask"] if prices["ask"] > 0 else prices["ltp"]
        else:
            price = prices["bid"] if prices["bid"] > 0 else prices["ltp"]

        return price if price > 0 else None

    def is_market_active(self, instrument_id: int, max_age_seconds: int = 60) -> bool:
        """Check if market is active (recent tick available).

        Args:
            instrument_id: Instrument ID
            max_age_seconds: Max age of tick to consider market active

        Returns:
            True if recent tick exists
        """
        tick = self.client.get_tick(instrument_id)
        if not tick:
            return False

        # Check tick age if cached_at available
        cached_at = tick.get("cached_at")
        if cached_at:
            from datetime import datetime
            try:
                cache_time = datetime.fromisoformat(cached_at)
                age = (datetime.now() - cache_time).total_seconds()
                return age < max_age_seconds
            except:
                pass

        # If no timestamp, assume active if tick exists
        return True
