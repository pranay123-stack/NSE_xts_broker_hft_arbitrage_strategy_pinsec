"""Signal dataclass - Single responsibility: Define signal structure."""

from dataclasses import dataclass
from enum import Enum
from typing import Optional
import uuid
import time


class SignalType(Enum):
    ENTRY = "entry"
    EXIT = "exit"


class SignalSide(Enum):
    BUY = "BUY"
    SELL = "SELL"


@dataclass(frozen=True)
class Signal:
    """Trading signal from strategy."""

    signal_id: str
    signal_type: SignalType
    instrument_id: int
    side: SignalSide
    quantity: int
    price: float
    strategy_id: str
    timestamp: int
    position_id: Optional[str] = None  # For exit signals

    def to_dict(self) -> dict:
        return {
            "signal_id": self.signal_id,
            "signal_type": self.signal_type.value,
            "instrument_id": self.instrument_id,
            "side": self.side.value,
            "quantity": self.quantity,
            "price": self.price,
            "strategy_id": self.strategy_id,
            "timestamp": self.timestamp,
            "position_id": self.position_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Signal":
        return cls(
            signal_id=data["signal_id"],
            signal_type=SignalType(data["signal_type"]),
            instrument_id=int(data["instrument_id"]),
            side=SignalSide(data["side"]),
            quantity=int(data["quantity"]),
            price=float(data["price"]),
            strategy_id=data["strategy_id"],
            timestamp=int(data["timestamp"]),
            position_id=data.get("position_id"),
        )

    @classmethod
    def create_entry(
        cls,
        instrument_id: int,
        side: SignalSide,
        quantity: int,
        price: float,
        strategy_id: str
    ) -> "Signal":
        return cls(
            signal_id=str(uuid.uuid4())[:8],
            signal_type=SignalType.ENTRY,
            instrument_id=instrument_id,
            side=side,
            quantity=quantity,
            price=price,
            strategy_id=strategy_id,
            timestamp=int(time.time() * 1000),
        )

    @classmethod
    def create_exit(
        cls,
        instrument_id: int,
        side: SignalSide,
        quantity: int,
        price: float,
        strategy_id: str,
        position_id: str
    ) -> "Signal":
        return cls(
            signal_id=str(uuid.uuid4())[:8],
            signal_type=SignalType.EXIT,
            instrument_id=instrument_id,
            side=side,
            quantity=quantity,
            price=price,
            strategy_id=strategy_id,
            timestamp=int(time.time() * 1000),
            position_id=position_id,
        )
