"""Price State - Single responsibility: Store current prices."""

from typing import Dict, Optional
from dataclasses import dataclass
import time


@dataclass
class PriceData:
    """Current price for an instrument."""
    ltp: float
    bid: float
    ask: float
    timestamp: int

    def is_stale(self, max_age_ms: int) -> bool:
        age = int(time.time() * 1000) - self.timestamp
        return age > max_age_ms


class PriceState:
    """Stores current prices for all instruments."""

    def __init__(self):
        self._prices: Dict[int, PriceData] = {}

    def update(self, instrument_id: int, ltp: float, bid: float, ask: float, timestamp: int) -> None:
        """Update price for instrument."""
        self._prices[instrument_id] = PriceData(
            ltp=ltp,
            bid=bid,
            ask=ask,
            timestamp=timestamp
        )

    def get(self, instrument_id: int) -> Optional[PriceData]:
        """Get price for instrument."""
        return self._prices.get(instrument_id)

    def get_ltp(self, instrument_id: int) -> Optional[float]:
        """Get LTP for instrument."""
        price = self._prices.get(instrument_id)
        return price.ltp if price else None

    def has_price(self, instrument_id: int) -> bool:
        """Check if price exists for instrument."""
        return instrument_id in self._prices

    def clear(self) -> None:
        """Clear all prices."""
        self._prices.clear()

    def get_all(self) -> Dict[int, PriceData]:
        """Get all prices."""
        return self._prices.copy()
