"""Risk Result dataclass - Single responsibility: Define risk result structure."""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class RiskResult:
    """Result of risk check."""

    order_id: str
    approved: bool
    reason: str = ""
    check_name: str = ""
    limit_value: float = 0.0
    actual_value: float = 0.0

    def to_dict(self) -> dict:
        return {
            "order_id": self.order_id,
            "approved": self.approved,
            "reason": self.reason,
            "check_name": self.check_name,
        }

    @classmethod
    def approve(cls, order_id: str) -> "RiskResult":
        return cls(order_id=order_id, approved=True)

    @classmethod
    def reject(
        cls,
        order_id: str,
        reason: str,
        check_name: str = "",
        limit_value: float = 0.0,
        actual_value: float = 0.0
    ) -> "RiskResult":
        return cls(
            order_id=order_id,
            approved=False,
            reason=reason,
            check_name=check_name,
            limit_value=limit_value,
            actual_value=actual_value
        )
