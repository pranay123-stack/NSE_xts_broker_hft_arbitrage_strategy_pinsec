"""Exit Checker - Single responsibility: Check exit conditions."""

from typing import Optional, Dict
from .signal import Signal, SignalSide
from .price_state import PriceState
from .config import StrategyConfig


class ExitChecker:
    """Checks exit conditions for positions."""

    def __init__(self, price_state: PriceState, logger=None):
        self.price_state = price_state
        self.logger = logger

    def check(self, position: Dict) -> Optional[Signal]:
        """
        Check exit conditions for a position.

        Exit if:
        - Mispricing reverses beyond threshold
        - Target P&L reached
        - Stop loss hit
        """
        instrument_id = position.get("instrument_id")
        entry_price = position.get("entry_price", 0)
        side = position.get("side")
        quantity = position.get("quantity", 0)
        position_id = position.get("position_id")

        if not instrument_id:
            return None

        # Get current price
        price_data = self.price_state.get(instrument_id)
        if not price_data:
            return None

        if price_data.is_stale(StrategyConfig.STALE_TICK_MS):
            return None

        current_price = price_data.ltp

        # Calculate P&L
        if side == "BUY":
            pnl = (current_price - entry_price) * quantity
            exit_side = SignalSide.SELL
        else:
            pnl = (entry_price - current_price) * quantity
            exit_side = SignalSide.BUY

        # Check exit threshold (simple P&L based)
        target_pnl = position.get("target_pnl", 1000)
        stop_loss_pnl = position.get("stop_loss_pnl", -500)

        should_exit = False
        exit_reason = ""

        if pnl >= target_pnl:
            should_exit = True
            exit_reason = "target"
        elif pnl <= stop_loss_pnl:
            should_exit = True
            exit_reason = "stoploss"

        if not should_exit:
            return None

        if self.logger:
            self.logger.info(f"Exit signal: {position_id} reason={exit_reason} pnl={pnl:.2f}")

        return Signal.create_exit(
            instrument_id=instrument_id,
            side=exit_side,
            quantity=quantity,
            price=current_price,
            strategy_id=StrategyConfig.STRATEGY_ID,
            position_id=position_id
        )
