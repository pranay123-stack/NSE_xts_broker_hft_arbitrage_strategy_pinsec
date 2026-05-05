"""Position Limit Check - Single responsibility: Check position limits."""

from typing import Dict
from .risk_result import RiskResult
from .config import RMSConfig


class PositionLimitCheck:
    """Checks position limits."""

    def __init__(self, logger=None):
        self.logger = logger
        self.current_positions: Dict[int, int] = {}  # instrument_id -> quantity

    def check(self, order: dict) -> RiskResult:
        """Check if order would exceed position limits."""
        order_id = order.get("order_id")
        instrument_id = order.get("instrument_id")
        side = order.get("side")
        quantity = order.get("quantity", 0)

        # Get current position
        current_qty = self.current_positions.get(instrument_id, 0)

        # Calculate new position
        if side == "BUY":
            new_qty = current_qty + quantity
        else:
            new_qty = current_qty - quantity

        # Check limit
        if abs(new_qty) > RMSConfig.MAX_POSITION_SIZE:
            return RiskResult.reject(
                order_id=order_id,
                reason=f"Position limit exceeded: {abs(new_qty)} > {RMSConfig.MAX_POSITION_SIZE}",
                check_name="position_limit"
            )

        return RiskResult.approve(order_id)

    def update_position(self, instrument_id: int, quantity_change: int) -> None:
        """Update position after fill."""
        current = self.current_positions.get(instrument_id, 0)
        self.current_positions[instrument_id] = current + quantity_change

    def get_position(self, instrument_id: int) -> int:
        """Get current position for instrument."""
        return self.current_positions.get(instrument_id, 0)

    def get_all_positions(self) -> Dict[int, int]:
        """Get all positions."""
        return self.current_positions.copy()

    def set_positions(self, positions: Dict[int, int]) -> None:
        """Set positions (used for crash recovery)."""
        self.current_positions = positions.copy()
