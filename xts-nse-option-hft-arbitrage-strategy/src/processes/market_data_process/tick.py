"""Tick dataclass - Single responsibility: Define tick structure."""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Tick:
    """Market data tick from XTS."""

    instrument_id: int
    ltp: float
    bid: float
    ask: float
    bid_qty: int
    ask_qty: int
    volume: int
    timestamp: int
    exchange: str = "NSE"

    def to_dict(self) -> dict:
        return {
            "instrument_id": self.instrument_id,
            "ltp": self.ltp,
            "bid": self.bid,
            "ask": self.ask,
            "bid_qty": self.bid_qty,
            "ask_qty": self.ask_qty,
            "volume": self.volume,
            "timestamp": self.timestamp,
            "exchange": self.exchange,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Tick":
        return cls(
            instrument_id=int(data["instrument_id"]),
            ltp=float(data["ltp"]),
            bid=float(data.get("bid", 0)),
            ask=float(data.get("ask", 0)),
            bid_qty=int(data.get("bid_qty", 0)),
            ask_qty=int(data.get("ask_qty", 0)),
            volume=int(data.get("volume", 0)),
            timestamp=int(data["timestamp"]),
            exchange=data.get("exchange", "NSE"),
        )
