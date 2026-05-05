"""Execution Response dataclass - Single responsibility: Define execution response structure."""

from dataclasses import dataclass
from typing import Optional
from enum import Enum


class ExecutionStatus(Enum):
    PLACED = "PLACED"
    FILLED = "FILLED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    ERROR = "ERROR"


@dataclass(frozen=True)
class ExecutionResponse:
    """Response from execution engine."""

    order_id: str
    status: ExecutionStatus
    filled_quantity: int = 0
    filled_price: float = 0.0
    exchange_order_id: Optional[str] = None
    rejection_reason: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "order_id": self.order_id,
            "status": self.status.value,
            "filled_quantity": self.filled_quantity,
            "filled_price": self.filled_price,
            "exchange_order_id": self.exchange_order_id,
            "rejection_reason": self.rejection_reason,
        }

    @classmethod
    def filled(
        cls,
        order_id: str,
        filled_quantity: int,
        filled_price: float,
        exchange_order_id: str
    ) -> "ExecutionResponse":
        return cls(
            order_id=order_id,
            status=ExecutionStatus.FILLED,
            filled_quantity=filled_quantity,
            filled_price=filled_price,
            exchange_order_id=exchange_order_id,
        )

    @classmethod
    def rejected(cls, order_id: str, reason: str) -> "ExecutionResponse":
        return cls(
            order_id=order_id,
            status=ExecutionStatus.REJECTED,
            rejection_reason=reason,
        )

    @classmethod
    def error(cls, order_id: str, reason: str) -> "ExecutionResponse":
        return cls(
            order_id=order_id,
            status=ExecutionStatus.ERROR,
            rejection_reason=reason,
        )
