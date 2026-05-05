"""P&L Calculator - Single responsibility: Calculate P&L."""

from typing import Dict
from .position import Position


class PnLCalculator:
    """Calculates P&L for positions."""

    def __init__(self, logger=None):
        self.logger = logger

    def calculate_unrealized(self, position: Position, current_price: float) -> float:
        """Calculate unrealized P&L for position."""
        return position.calculate_pnl(current_price)

    def calculate_total(self, positions: Dict[str, Position]) -> Dict[str, float]:
        """Calculate total P&L summary."""
        total_realized = 0.0
        total_unrealized = 0.0

        for position in positions.values():
            total_realized += position.realized_pnl
            total_unrealized += position.unrealized_pnl

        return {
            "realized_pnl": total_realized,
            "unrealized_pnl": total_unrealized,
            "total_pnl": total_realized + total_unrealized,
            "position_count": len(positions),
        }

    def calculate_by_strategy(self, positions: Dict[str, Position]) -> Dict[str, Dict[str, float]]:
        """Calculate P&L grouped by strategy."""
        by_strategy: Dict[str, Dict[str, float]] = {}

        for position in positions.values():
            strategy_id = position.strategy_id

            if strategy_id not in by_strategy:
                by_strategy[strategy_id] = {
                    "realized_pnl": 0.0,
                    "unrealized_pnl": 0.0,
                    "position_count": 0,
                }

            by_strategy[strategy_id]["realized_pnl"] += position.realized_pnl
            by_strategy[strategy_id]["unrealized_pnl"] += position.unrealized_pnl
            by_strategy[strategy_id]["position_count"] += 1

        return by_strategy
