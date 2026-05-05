"""Subscription dataclass - Single responsibility: Define subscription structure."""

from dataclasses import dataclass
from typing import List, Optional
from enum import Enum


class SubscriptionAction(Enum):
    SUBSCRIBE = "subscribe"
    UNSUBSCRIBE = "unsubscribe"


@dataclass(frozen=True)
class Subscription:
    """Subscription request from Strategy.

    Supports two formats:
    1. Direct instrument IDs: {"action": "subscribe", "instrument_ids": [123, 456]}
    2. ATM strike format: {"action": "subscribe", "atm_strike": 24500, "expiry": "25Nov2025", "option_types": ["CE", "PE"]}
    """

    action: SubscriptionAction
    instrument_ids: Optional[List[int]] = None
    exchange: str = "NFO"
    # ATM strike format fields
    atm_strike: Optional[int] = None
    expiry: Optional[str] = None
    option_types: Optional[List[str]] = None

    def to_dict(self) -> dict:
        result = {
            "action": self.action.value,
            "exchange": self.exchange,
        }
        if self.instrument_ids:
            result["instrument_ids"] = self.instrument_ids
        if self.atm_strike:
            result["atm_strike"] = self.atm_strike
            result["expiry"] = self.expiry
            result["option_types"] = self.option_types
        return result

    @classmethod
    def from_dict(cls, data: dict) -> "Subscription":
        return cls(
            action=SubscriptionAction(data["action"]),
            instrument_ids=data.get("instrument_ids"),
            exchange=data.get("exchange", "NFO"),
            atm_strike=data.get("atm_strike"),
            expiry=data.get("expiry"),
            option_types=data.get("option_types", ["CE", "PE"]),
        )

    @property
    def is_atm_format(self) -> bool:
        """Check if this is an ATM strike format subscription."""
        return self.atm_strike is not None and self.expiry is not None
