"""Multi-leg Risk Check - Single responsibility: Check aggregate risk for multi-leg orders."""

from typing import Dict, Tuple, List
from .config import RMSConfig


class MultilegRiskResult:
    """Result of multi-leg risk check."""

    def __init__(
        self,
        multileg_id: str,
        approved: bool,
        rejection_reasons: Dict[str, str] = None,
    ):
        self.multileg_id = multileg_id
        self.approved = approved
        self.rejection_reasons = rejection_reasons or {}

    @classmethod
    def approve(cls, multileg_id: str) -> "MultilegRiskResult":
        return cls(multileg_id=multileg_id, approved=True)

    @classmethod
    def reject(cls, multileg_id: str, rejection_reasons: Dict[str, str]) -> "MultilegRiskResult":
        return cls(multileg_id=multileg_id, approved=False, rejection_reasons=rejection_reasons)

    def to_dict(self) -> dict:
        return {
            "multileg_id": self.multileg_id,
            "approved": self.approved,
            "rejection_reasons": self.rejection_reasons,
        }


class MultilegRiskCheck:
    """Aggregate risk checks for multi-leg orders.

    Checks:
    1. Aggregate position limit (sum of all legs)
    2. Aggregate order value
    3. Per-leg size limits
    4. Daily loss limit
    """

    def __init__(self, logger=None):
        self.logger = logger

        # Configurable limits
        self.max_aggregate_position = RMSConfig.MAX_POSITION_SIZE * 3  # 3x for multi-leg
        self.max_aggregate_value = RMSConfig.MAX_ORDER_VALUE * 3  # 3x for multi-leg
        self.max_leg_quantity = RMSConfig.MAX_ORDER_QUANTITY
        self.max_daily_loss = RMSConfig.MAX_DAILY_LOSS

        # Current state (will be set by handler)
        self.current_positions: Dict[int, int] = {}  # instrument_id -> position
        self.current_daily_pnl: float = 0.0

    def set_positions(self, positions: Dict[int, int]) -> None:
        """Set current positions from recovery."""
        self.current_positions = positions

    def set_daily_pnl(self, pnl: float) -> None:
        """Set current daily P&L from recovery."""
        self.current_daily_pnl = pnl

    def check(self, request: dict) -> MultilegRiskResult:
        """Run all multi-leg risk checks.

        Args:
            request: Multi-leg order request with legs

        Returns:
            MultilegRiskResult
        """
        multileg_id = request.get("multileg_id")
        legs = request.get("legs", [])

        rejection_reasons = {}

        # Check 1: Per-leg size limits
        for leg in legs:
            leg_id = leg.get("leg_id")
            quantity = leg.get("quantity", 0)

            if quantity > self.max_leg_quantity:
                rejection_reasons[leg_id] = (
                    f"Leg quantity {quantity} exceeds max {self.max_leg_quantity}"
                )

        # Check 2: Aggregate position after fills
        position_breach = self._check_aggregate_position(legs)
        if position_breach:
            # Add to rejection reasons
            for leg_id, reason in position_breach.items():
                rejection_reasons[leg_id] = reason

        # Check 3: Aggregate order value
        value_breach = self._check_aggregate_value(legs)
        if value_breach:
            for leg_id, reason in value_breach.items():
                rejection_reasons[leg_id] = reason

        # Check 4: Daily loss limit
        if self.current_daily_pnl <= -self.max_daily_loss:
            # All legs rejected due to daily loss
            for leg in legs:
                rejection_reasons[leg["leg_id"]] = (
                    f"Daily loss limit breached (P&L: {self.current_daily_pnl})"
                )

        if rejection_reasons:
            if self.logger:
                self.logger.warning(
                    f"Multileg {multileg_id} risk rejected: {rejection_reasons}"
                )
            return MultilegRiskResult.reject(multileg_id, rejection_reasons)

        if self.logger:
            self.logger.info(f"Multileg {multileg_id} risk approved")

        return MultilegRiskResult.approve(multileg_id)

    def _check_aggregate_position(self, legs: List[dict]) -> Dict[str, str]:
        """Check if aggregate position would breach limits.

        Returns dict of leg_id -> rejection reason
        """
        breaches = {}

        # Calculate net position change per instrument
        position_changes: Dict[int, int] = {}
        leg_contributions: Dict[str, Tuple[int, int]] = {}  # leg_id -> (inst_id, change)

        for leg in legs:
            leg_id = leg.get("leg_id")
            inst_id = leg.get("instrument_id")
            quantity = leg.get("quantity", 0)
            side = leg.get("side", "")

            change = quantity if side == "BUY" else -quantity
            position_changes[inst_id] = position_changes.get(inst_id, 0) + change
            leg_contributions[leg_id] = (inst_id, change)

        # Check each instrument's resulting position
        total_aggregate = 0
        for inst_id, change in position_changes.items():
            current = self.current_positions.get(inst_id, 0)
            resulting = abs(current + change)
            total_aggregate += resulting

        # Check aggregate across all instruments
        if total_aggregate > self.max_aggregate_position:
            # Mark all legs as contributing to breach
            for leg_id, (inst_id, change) in leg_contributions.items():
                breaches[leg_id] = (
                    f"Aggregate position {total_aggregate} exceeds limit {self.max_aggregate_position}"
                )

        return breaches

    def _check_aggregate_value(self, legs: List[dict]) -> Dict[str, str]:
        """Check if aggregate order value would breach limits.

        Returns dict of leg_id -> rejection reason
        """
        breaches = {}

        # Calculate total value
        total_value = 0.0
        for leg in legs:
            quantity = leg.get("quantity", 0)
            price = leg.get("price", 0)

            # Use a reference price if price is 0 (market order)
            if price <= 0:
                # Estimate with reasonable market price
                price = 20000  # Conservative estimate for index options

            leg_value = quantity * price
            total_value += leg_value

        if total_value > self.max_aggregate_value:
            for leg in legs:
                breaches[leg["leg_id"]] = (
                    f"Aggregate value {total_value:.2f} exceeds limit {self.max_aggregate_value}"
                )

        return breaches

    def update_position(self, instrument_id: int, quantity_change: int) -> None:
        """Update position after fill."""
        current = self.current_positions.get(instrument_id, 0)
        self.current_positions[instrument_id] = current + quantity_change

    def update_pnl(self, pnl_change: float) -> None:
        """Update P&L after trade."""
        self.current_daily_pnl += pnl_change
