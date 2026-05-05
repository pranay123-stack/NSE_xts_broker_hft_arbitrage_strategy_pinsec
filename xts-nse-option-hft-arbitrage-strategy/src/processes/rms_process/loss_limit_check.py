"""Loss Limit Check - Single responsibility: Check daily loss limits."""

from .risk_result import RiskResult
from .config import RMSConfig


class LossLimitCheck:
    """Checks daily loss limits."""

    def __init__(self, logger=None):
        self.logger = logger
        self.daily_pnl: float = 0.0
        self.realized_pnl: float = 0.0

    def check(self, order: dict) -> RiskResult:
        """Check if daily loss limit is breached."""
        order_id = order.get("order_id")

        # If already at loss limit, reject
        if self.daily_pnl <= -RMSConfig.MAX_DAILY_LOSS:
            return RiskResult.reject(
                order_id=order_id,
                reason=f"Daily loss limit breached: {self.daily_pnl:.2f}",
                check_name="daily_loss"
            )

        return RiskResult.approve(order_id)

    def update_pnl(self, pnl_change: float) -> None:
        """Update daily P&L after trade."""
        self.daily_pnl += pnl_change

        if self.logger and self.daily_pnl <= -RMSConfig.MAX_DAILY_LOSS * 0.8:
            self.logger.warning(f"Daily P&L warning: {self.daily_pnl:.2f}")

    def reset_daily(self) -> None:
        """Reset daily P&L (call at day start)."""
        self.daily_pnl = 0.0

    def get_daily_pnl(self) -> float:
        """Get current daily P&L."""
        return self.daily_pnl

    def get_realized_pnl(self) -> float:
        """Get realized P&L."""
        return self.realized_pnl

    def set_pnl(self, daily_pnl: float, realized_pnl: float) -> None:
        """Set P&L values (used for crash recovery)."""
        self.daily_pnl = daily_pnl
        self.realized_pnl = realized_pnl

    def is_breached(self) -> bool:
        """Check if loss limit is breached."""
        return self.daily_pnl <= -RMSConfig.MAX_DAILY_LOSS
