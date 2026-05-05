"""Order dataclass - Single responsibility: Define order structure."""

from dataclasses import dataclass
from enum import Enum
from typing import Optional
import uuid
import time


class OrderStatus(Enum):
    PENDING = "PENDING"
    RISK_PENDING = "RISK_PENDING"
    RISK_APPROVED = "RISK_APPROVED"
    RISK_REJECTED = "RISK_REJECTED"
    EXECUTION_PENDING = "EXECUTION_PENDING"
    FILLED = "FILLED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class OrderSide(Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"


@dataclass
class Order:
    """Order entity."""

    order_id: str
    signal_id: str
    instrument_id: int
    side: OrderSide
    quantity: int
    price: float
    order_type: OrderType
    status: OrderStatus
    strategy_id: str
    created_at: int
    filled_quantity: int = 0
    filled_price: float = 0.0
    exchange_order_id: Optional[str] = None
    position_id: Optional[str] = None
    rejection_reason: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "order_id": self.order_id,
            "signal_id": self.signal_id,
            "instrument_id": self.instrument_id,
            "side": self.side.value,
            "quantity": self.quantity,
            "price": self.price,
            "order_type": self.order_type.value,
            "status": self.status.value,
            "strategy_id": self.strategy_id,
            "created_at": self.created_at,
            "filled_quantity": self.filled_quantity,
            "filled_price": self.filled_price,
            "exchange_order_id": self.exchange_order_id,
            "position_id": self.position_id,
            "rejection_reason": self.rejection_reason,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Order":
        return cls(
            order_id=data["order_id"],
            signal_id=data["signal_id"],
            instrument_id=int(data["instrument_id"]),
            side=OrderSide(data["side"]),
            quantity=int(data["quantity"]),
            price=float(data["price"]),
            order_type=OrderType(data["order_type"]),
            status=OrderStatus(data["status"]),
            strategy_id=data["strategy_id"],
            created_at=int(data["created_at"]),
            filled_quantity=int(data.get("filled_quantity", 0)),
            filled_price=float(data.get("filled_price", 0)),
            exchange_order_id=data.get("exchange_order_id"),
            position_id=data.get("position_id"),
            rejection_reason=data.get("rejection_reason"),
        )

    @classmethod
    def from_signal(cls, signal_data: dict) -> "Order":
        """Create order from signal data."""
        return cls(
            order_id=str(uuid.uuid4())[:8],
            signal_id=signal_data["signal_id"],
            instrument_id=int(signal_data["instrument_id"]),
            side=OrderSide(signal_data["side"]),
            quantity=int(signal_data["quantity"]),
            price=float(signal_data["price"]),
            order_type=OrderType.LIMIT,
            status=OrderStatus.PENDING,
            strategy_id=signal_data["strategy_id"],
            created_at=int(time.time() * 1000),
            position_id=signal_data.get("position_id"),
        )
