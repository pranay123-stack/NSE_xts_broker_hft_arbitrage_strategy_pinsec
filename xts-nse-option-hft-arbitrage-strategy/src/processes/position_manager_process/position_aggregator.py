"""Position Aggregator - Single responsibility: Aggregate positions by instrument."""

from typing import Dict, Optional
from .position import Position, PositionStatus
import time


class PositionAggregator:
    """Aggregates positions by instrument."""

    def __init__(self, logger=None):
        self.logger = logger
        self._positions: Dict[str, Position] = {}  # position_id -> Position
        self._by_instrument: Dict[int, str] = {}  # instrument_id -> position_id

    def process_fill(self, fill_data: dict) -> Position:
        """Process fill and update/create position."""
        instrument_id = int(fill_data.get("instrument_id", 0))
        existing_pos_id = self._by_instrument.get(instrument_id)

        if existing_pos_id and existing_pos_id in self._positions:
            # Update existing position
            return self._update_position(existing_pos_id, fill_data)
        else:
            # Create new position
            return self._create_position(fill_data)

    def _create_position(self, fill_data: dict) -> Position:
        """Create new position from fill."""
        position = Position.from_fill(fill_data)
        self._positions[position.position_id] = position
        self._by_instrument[position.instrument_id] = position.position_id

        if self.logger:
            self.logger.info(
                f"Position created: {position.position_id} "
                f"{position.side} {position.quantity} @ {position.entry_price}"
            )

        return position

    def _update_position(self, position_id: str, fill_data: dict) -> Position:
        """Update existing position with fill."""
        position = self._positions[position_id]
        fill_side = fill_data.get("side")
        fill_qty = int(fill_data.get("quantity", 0))
        fill_price = float(fill_data.get("price", 0))

        now = int(time.time() * 1000)

        if fill_side == position.side:
            # Adding to position - average price
            total_qty = position.quantity + fill_qty
            avg_price = (
                (position.entry_price * position.quantity) +
                (fill_price * fill_qty)
            ) / total_qty

            updated = Position(
                position_id=position.position_id,
                instrument_id=position.instrument_id,
                side=position.side,
                quantity=total_qty,
                entry_price=avg_price,
                current_price=fill_price,
                realized_pnl=position.realized_pnl,
                unrealized_pnl=position.calculate_pnl(fill_price),
                status=PositionStatus.OPEN,
                strategy_id=position.strategy_id,
                created_at=position.created_at,
                updated_at=now,
            )
        else:
            # Reducing/closing position
            if fill_qty >= position.quantity:
                # Closing position
                realized = position.calculate_pnl(fill_price)
                updated = Position(
                    position_id=position.position_id,
                    instrument_id=position.instrument_id,
                    side=position.side,
                    quantity=0,
                    entry_price=position.entry_price,
                    current_price=fill_price,
                    realized_pnl=position.realized_pnl + realized,
                    unrealized_pnl=0.0,
                    status=PositionStatus.CLOSED,
                    strategy_id=position.strategy_id,
                    created_at=position.created_at,
                    updated_at=now,
                    closed_at=now,
                )
                # Remove from instrument mapping
                self._by_instrument.pop(position.instrument_id, None)
            else:
                # Partial close
                closed_qty = fill_qty
                remaining_qty = position.quantity - closed_qty
                partial_realized = position.calculate_pnl(fill_price) * (closed_qty / position.quantity)

                updated = Position(
                    position_id=position.position_id,
                    instrument_id=position.instrument_id,
                    side=position.side,
                    quantity=remaining_qty,
                    entry_price=position.entry_price,
                    current_price=fill_price,
                    realized_pnl=position.realized_pnl + partial_realized,
                    unrealized_pnl=position.calculate_pnl(fill_price) * (remaining_qty / position.quantity),
                    status=PositionStatus.PARTIAL,
                    strategy_id=position.strategy_id,
                    created_at=position.created_at,
                    updated_at=now,
                )

        self._positions[position_id] = updated

        if self.logger:
            self.logger.info(
                f"Position updated: {position_id} "
                f"qty={updated.quantity} status={updated.status.value}"
            )

        return updated

    def get(self, position_id: str) -> Optional[Position]:
        """Get position by ID."""
        return self._positions.get(position_id)

    def get_by_instrument(self, instrument_id: int) -> Optional[Position]:
        """Get position by instrument ID."""
        pos_id = self._by_instrument.get(instrument_id)
        return self._positions.get(pos_id) if pos_id else None

    def get_all_open(self) -> Dict[str, Position]:
        """Get all open positions."""
        return {
            pid: pos for pid, pos in self._positions.items()
            if pos.status != PositionStatus.CLOSED
        }

    def get_all(self) -> Dict[str, Position]:
        """Get all positions."""
        return self._positions.copy()
