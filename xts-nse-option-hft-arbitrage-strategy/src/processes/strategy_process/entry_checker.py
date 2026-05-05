"""Entry Checker - Single responsibility: Check entry conditions."""

from typing import Optional, Dict
from .signal import Signal, SignalSide
from .price_state import PriceState
from .config import StrategyConfig


class EntryChecker:
    """Checks entry conditions for arbitrage strategy."""

    def __init__(self, price_state: PriceState, logger=None):
        self.price_state = price_state
        self.logger = logger

    def check(
        self,
        call_id: int,
        put_id: int,
        future_id: int,
        strike: float,
        active_positions: Dict[str, dict]
    ) -> Optional[Signal]:
        """
        Check put-call parity entry condition.

        Put-Call Parity: C - P = F - K
        Where: C=Call, P=Put, F=Future, K=Strike

        If actual spread != theoretical spread by threshold, generate signal.
        """
        # Get prices
        call_price = self.price_state.get(call_id)
        put_price = self.price_state.get(put_id)
        future_price = self.price_state.get(future_id)

        if not all([call_price, put_price, future_price]):
            return None

        # Check if stale (data older than STALE_TICK_MS)
        if any([
            call_price.is_stale(StrategyConfig.STALE_TICK_MS),
            put_price.is_stale(StrategyConfig.STALE_TICK_MS),
            future_price.is_stale(StrategyConfig.STALE_TICK_MS)
        ]):
            return None

        # Calculate spreads using Put-Call Parity: C - P = F - K
        # Synthetic = C - P (what market is pricing)
        # Theoretical = F - K (what it should be)
        synthetic_spread = call_price.ltp - put_price.ltp
        futures_basis = future_price.ltp - strike

        # ARB1: Futures overpriced -> (F-K) - (C-P) > threshold
        # ARB2: Synthetic overpriced -> (C-P) - (F-K) > threshold
        arb1_spread = futures_basis - synthetic_spread  # Futures overpriced
        arb2_spread = synthetic_spread - futures_basis  # Synthetic overpriced

        # Calculate expected P&L per lot
        expected_pnl = abs(max(arb1_spread, arb2_spread)) * StrategyConfig.LOT_SIZE

        # Log arbitrage calculation (v3 style)
        if self.logger:
            self.logger.info(
                f"[ARB CALC] FUT={future_price.ltp:.2f}, CALL={call_price.ltp:.2f}, "
                f"PUT={put_price.ltp:.2f}, K={strike:.0f} | "
                f"Synthetic={synthetic_spread:.2f}, Basis={futures_basis:.2f} | "
                f"ARB1={arb1_spread:.2f}, ARB2={arb2_spread:.2f} | "
                f"Threshold={StrategyConfig.ENTRY_THRESHOLD}"
            )

        # Check if any arbitrage opportunity exists
        if arb1_spread < StrategyConfig.ENTRY_THRESHOLD and arb2_spread < StrategyConfig.ENTRY_THRESHOLD:
            return None

        # Check position limit
        if len(active_positions) >= StrategyConfig.MAX_POSITION_SIZE:
            if self.logger:
                self.logger.warning(f"[ARB LIMIT] Position limit reached ({len(active_positions)})")
            return None

        # Generate signal based on which arbitrage is profitable
        if arb1_spread >= StrategyConfig.ENTRY_THRESHOLD:
            # ARB1: Futures overpriced relative to synthetic
            # Strategy: BUY Call, SELL Put, SELL Futures (but we just trade options)
            if self.logger:
                self.logger.info(
                    f"[ENTRY SIGNAL] ARB1 | Strike={strike:.0f} | "
                    f"Spread={arb1_spread:.2f} | Expected=Rs.{expected_pnl:.2f} | "
                    f"Action: BUY CALL @ {call_price.ltp:.2f}"
                )
            return Signal.create_entry(
                instrument_id=call_id,
                side=SignalSide.BUY,
                quantity=StrategyConfig.LOT_SIZE,
                price=call_price.ltp,
                strategy_id=StrategyConfig.STRATEGY_ID
            )
        else:
            # ARB2: Synthetic overpriced relative to futures
            # Strategy: SELL Call, BUY Put, BUY Futures (but we just trade options)
            if self.logger:
                self.logger.info(
                    f"[ENTRY SIGNAL] ARB2 | Strike={strike:.0f} | "
                    f"Spread={arb2_spread:.2f} | Expected=Rs.{expected_pnl:.2f} | "
                    f"Action: SELL CALL @ {call_price.ltp:.2f}"
                )
            return Signal.create_entry(
                instrument_id=call_id,
                side=SignalSide.SELL,
                quantity=StrategyConfig.LOT_SIZE,
                price=call_price.ltp,
                strategy_id=StrategyConfig.STRATEGY_ID
            )
