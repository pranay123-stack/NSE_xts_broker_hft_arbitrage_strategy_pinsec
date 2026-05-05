"""Multi-leg Order - Single responsibility: Define multi-leg order structure."""

from dataclasses import dataclass, field
from typing import List, Dict, Optional
from enum import Enum
from datetime import datetime
import uuid


class MultilegStatus(str, Enum):
    """Multi-leg order status."""
    PENDING = "PENDING"                    # Created, not yet sent
    RISK_PENDING = "RISK_PENDING"          # Sent to RMS
    RISK_APPROVED = "RISK_APPROVED"        # All legs approved
    RISK_REJECTED = "RISK_REJECTED"        # One or more legs rejected
    EXECUTION_PENDING = "EXECUTION_PENDING"  # Sent to execution
    PARTIAL_FILLED = "PARTIAL_FILLED"      # Some legs filled
    FILLED = "FILLED"                      # All legs filled
    PARTIAL_REJECTED = "PARTIAL_REJECTED"  # Some legs rejected by exchange
    REJECTED = "REJECTED"                  # All legs rejected
    CANCELLED = "CANCELLED"                # Cancelled


@dataclass
class LegOrder:
    """Single leg of a multi-leg order."""
    leg_id: str
    multileg_id: str
    leg_number: int                    # 1, 2, 3
    instrument_id: int
    symbol: str
    side: str                          # BUY or SELL
    quantity: int                      # Total quantity (lots × lot_size)
    lots: int                          # Number of lots
    lot_size: int                      # Qty per lot
    price: float = 0.0                 # Limit price (0 = market)
    order_type: str = "MARKET"         # MARKET or LIMIT
    status: str = "PENDING"
    filled_quantity: int = 0
    filled_price: float = 0.0
    exchange_order_id: str = ""
    rejection_reason: str = ""
    created_at: int = field(default_factory=lambda: int(datetime.now().timestamp() * 1000))
    updated_at: int = field(default_factory=lambda: int(datetime.now().timestamp() * 1000))

    def to_dict(self) -> dict:
        return {
            "leg_id": self.leg_id,
            "multileg_id": self.multileg_id,
            "leg_number": self.leg_number,
            "instrument_id": self.instrument_id,
            "symbol": self.symbol,
            "side": self.side,
            "quantity": self.quantity,
            "lots": self.lots,
            "lot_size": self.lot_size,
            "price": self.price,
            "order_type": self.order_type,
            "status": self.status,
            "filled_quantity": self.filled_quantity,
            "filled_price": self.filled_price,
            "exchange_order_id": self.exchange_order_id,
            "rejection_reason": self.rejection_reason,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "LegOrder":
        return cls(
            leg_id=data["leg_id"],
            multileg_id=data["multileg_id"],
            leg_number=data["leg_number"],
            instrument_id=data["instrument_id"],
            symbol=data["symbol"],
            side=data["side"],
            quantity=data["quantity"],
            lots=data["lots"],
            lot_size=data["lot_size"],
            price=data.get("price", 0.0),
            order_type=data.get("order_type", "MARKET"),
            status=data.get("status", "PENDING"),
            filled_quantity=data.get("filled_quantity", 0),
            filled_price=data.get("filled_price", 0.0),
            exchange_order_id=data.get("exchange_order_id", ""),
            rejection_reason=data.get("rejection_reason", ""),
            created_at=data.get("created_at", 0),
            updated_at=data.get("updated_at", 0),
        )


@dataclass
class MultilegOrder:
    """Multi-leg order (e.g., 3-leg arbitrage)."""
    multileg_id: str
    signal_id: str
    strategy_id: str
    num_legs: int
    legs: List[LegOrder] = field(default_factory=list)
    status: MultilegStatus = MultilegStatus.PENDING
    rejection_reason: str = ""
    created_at: int = field(default_factory=lambda: int(datetime.now().timestamp() * 1000))
    updated_at: int = field(default_factory=lambda: int(datetime.now().timestamp() * 1000))

    # Aggregate metrics
    total_quantity: int = 0
    total_filled: int = 0
    total_value: float = 0.0

    @classmethod
    def create(
        cls,
        signal_id: str,
        strategy_id: str,
        legs_config: List[Dict],
        lot_size: int = 75
    ) -> "MultilegOrder":
        """Create multi-leg order from signal.

        Args:
            signal_id: Original signal ID
            strategy_id: Strategy ID
            legs_config: List of leg configs:
                [
                    {"instrument_id": 123, "symbol": "NIFTY", "side": "BUY", "lots": 300},
                    {"instrument_id": 456, "symbol": "BANKNIFTY", "side": "SELL", "lots": 300},
                    {"instrument_id": 789, "symbol": "FINNIFTY", "side": "BUY", "lots": 300},
                ]
            lot_size: Quantity per lot (default 75)

        Returns:
            MultilegOrder instance
        """
        multileg_id = f"ML-{uuid.uuid4().hex[:12]}"
        legs = []
        total_qty = 0

        for i, leg_config in enumerate(legs_config):
            lots = leg_config["lots"]
            quantity = lots * lot_size

            leg = LegOrder(
                leg_id=f"{multileg_id}-L{i+1}",
                multileg_id=multileg_id,
                leg_number=i + 1,
                instrument_id=leg_config["instrument_id"],
                symbol=leg_config["symbol"],
                side=leg_config["side"],
                quantity=quantity,
                lots=lots,
                lot_size=lot_size,
                price=leg_config.get("price", 0.0),
                order_type=leg_config.get("order_type", "MARKET"),
            )
            legs.append(leg)
            total_qty += quantity

        return cls(
            multileg_id=multileg_id,
            signal_id=signal_id,
            strategy_id=strategy_id,
            num_legs=len(legs),
            legs=legs,
            total_quantity=total_qty,
        )

    def to_dict(self) -> dict:
        return {
            "multileg_id": self.multileg_id,
            "signal_id": self.signal_id,
            "strategy_id": self.strategy_id,
            "num_legs": self.num_legs,
            "legs": [leg.to_dict() for leg in self.legs],
            "status": self.status.value,
            "rejection_reason": self.rejection_reason,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "total_quantity": self.total_quantity,
            "total_filled": self.total_filled,
            "total_value": self.total_value,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MultilegOrder":
        legs = [LegOrder.from_dict(leg) for leg in data.get("legs", [])]
        return cls(
            multileg_id=data["multileg_id"],
            signal_id=data["signal_id"],
            strategy_id=data["strategy_id"],
            num_legs=data["num_legs"],
            legs=legs,
            status=MultilegStatus(data["status"]),
            rejection_reason=data.get("rejection_reason", ""),
            created_at=data.get("created_at", 0),
            updated_at=data.get("updated_at", 0),
            total_quantity=data.get("total_quantity", 0),
            total_filled=data.get("total_filled", 0),
            total_value=data.get("total_value", 0.0),
        )

    def get_leg(self, leg_number: int) -> Optional[LegOrder]:
        """Get leg by number (1-indexed)."""
        for leg in self.legs:
            if leg.leg_number == leg_number:
                return leg
        return None

    def get_leg_by_id(self, leg_id: str) -> Optional[LegOrder]:
        """Get leg by ID."""
        for leg in self.legs:
            if leg.leg_id == leg_id:
                return leg
        return None

    def update_leg_status(
        self,
        leg_id: str,
        status: str,
        filled_quantity: int = 0,
        filled_price: float = 0.0,
        exchange_order_id: str = "",
        rejection_reason: str = ""
    ) -> bool:
        """Update leg status and recalculate aggregate."""
        for leg in self.legs:
            if leg.leg_id == leg_id:
                leg.status = status
                leg.filled_quantity = filled_quantity
                leg.filled_price = filled_price
                leg.exchange_order_id = exchange_order_id
                leg.rejection_reason = rejection_reason
                leg.updated_at = int(datetime.now().timestamp() * 1000)

                # Recalculate aggregates
                self._recalculate_aggregates()
                return True
        return False

    def _recalculate_aggregates(self):
        """Recalculate aggregate metrics and status."""
        self.total_filled = sum(leg.filled_quantity for leg in self.legs)
        self.total_value = sum(leg.filled_quantity * leg.filled_price for leg in self.legs)
        self.updated_at = int(datetime.now().timestamp() * 1000)

        # Determine overall status
        filled_count = sum(1 for leg in self.legs if leg.status == "FILLED")
        rejected_count = sum(1 for leg in self.legs if leg.status in ["REJECTED", "RISK_REJECTED"])
        pending_count = sum(1 for leg in self.legs if leg.status in ["PENDING", "EXECUTION_PENDING"])

        if filled_count == self.num_legs:
            self.status = MultilegStatus.FILLED
        elif rejected_count == self.num_legs:
            self.status = MultilegStatus.REJECTED
        elif rejected_count > 0 and pending_count == 0:
            self.status = MultilegStatus.PARTIAL_REJECTED
        elif filled_count > 0 and pending_count > 0:
            self.status = MultilegStatus.PARTIAL_FILLED
        elif rejected_count > 0:
            self.status = MultilegStatus.RISK_REJECTED

    def is_complete(self) -> bool:
        """Check if all legs are in terminal state."""
        terminal_states = {"FILLED", "REJECTED", "RISK_REJECTED", "CANCELLED"}
        return all(leg.status in terminal_states for leg in self.legs)

    def all_legs_approved(self) -> bool:
        """Check if all legs passed risk check."""
        return all(leg.status == "RISK_APPROVED" for leg in self.legs)

    def any_leg_rejected(self) -> bool:
        """Check if any leg was rejected."""
        return any(leg.status in ["REJECTED", "RISK_REJECTED"] for leg in self.legs)
