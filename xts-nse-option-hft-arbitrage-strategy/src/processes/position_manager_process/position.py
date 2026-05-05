"""Position dataclass - Single responsibility: Define position structure."""

from dataclasses import dataclass
from typing import Optional
from enum import Enum
import time


class PositionStatus(Enum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    PARTIAL = "PARTIAL"


@dataclass
class Position:
    """Trading position entity."""

    position_id: str
    instrument_id: int
    side: str  # BUY or SELL
    quantity: int
    entry_price: float
    current_price: float
    realized_pnl: float
    unrealized_pnl: float
    status: PositionStatus
    strategy_id: str
    created_at: int
    updated_at: int
    closed_at: Optional[int] = None

    def to_dict(self) -> dict:
        return {
            "position_id": self.position_id,
            "instrument_id": self.instrument_id,
            "side": self.side,
            "quantity": self.quantity,
            "entry_price": self.entry_price,
            "current_price": self.current_price,
            "realized_pnl": self.realized_pnl,
            "unrealized_pnl": self.unrealized_pnl,
            "status": self.status.value,
            "strategy_id": self.strategy_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "closed_at": self.closed_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Position":
        return cls(
            position_id=data["position_id"],
            instrument_id=int(data["instrument_id"]),
            side=data["side"],
            quantity=int(data["quantity"]),
            entry_price=float(data["entry_price"]),
            current_price=float(data.get("current_price", data["entry_price"])),
            realized_pnl=float(data.get("realized_pnl", 0)),
            unrealized_pnl=float(data.get("unrealized_pnl", 0)),
            status=PositionStatus(data.get("status", "OPEN")),
            strategy_id=data["strategy_id"],
            created_at=int(data["created_at"]),
            updated_at=int(data.get("updated_at", data["created_at"])),
            closed_at=int(data["closed_at"]) if data.get("closed_at") else None,
        )

    @classmethod
    def from_fill(cls, fill_data: dict) -> "Position":
        """Create position from order fill."""
        now = int(time.time() * 1000)
        return cls(
            position_id=f"POS_{fill_data.get('order_id', '')}",
            instrument_id=int(fill_data["instrument_id"]),
            side=fill_data["side"],
            quantity=int(fill_data["quantity"]),
            entry_price=float(fill_data["price"]),
            current_price=float(fill_data["price"]),
            realized_pnl=0.0,
            unrealized_pnl=0.0,
            status=PositionStatus.OPEN,
            strategy_id=fill_data.get("strategy_id", ""),
            created_at=now,
            updated_at=now,
        )

    def calculate_pnl(self, current_price: float) -> float:
        """Calculate unrealized P&L."""
        if self.side == "BUY":
            return (current_price - self.entry_price) * self.quantity
        else:
            return (self.entry_price - current_price) * self.quantity

    def total_pnl(self) -> float:
        """Get total P&L (realized + unrealized)."""
        return self.realized_pnl + self.unrealized_pnl
