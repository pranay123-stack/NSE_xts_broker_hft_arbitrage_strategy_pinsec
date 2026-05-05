"""Subscription Manager - Send dynamic subscription requests to Market Data."""

import json
from datetime import datetime
from typing import Set, Tuple, List
from src.shared.redis import HFTClient
from .config import StrategyConfig


class SubscriptionManager:
    """
    Manages market data subscription requests.

    Sends subscription requests to market data publisher for:
    - ATM strike CE/PE options
    - Futures instrument

    Request format:
    {
        "action": "subscribe",
        "expiry": "25Nov2025",
        "atm_strike": 24500,
        "option_types": ["CE", "PE"],
        "timestamp": "2025-12-05T11:30:00"
    }
    """

    def __init__(self, client: HFTClient, logger=None):
        self.client = client
        self.logger = logger
        self._subscribed: Set[Tuple[int, str]] = set()  # (strike, expiry)
        self.control_channel = "xts:subscriptions"

    def send_subscription_request(
        self,
        strike: int,
        expiry: str,
        option_types: List[str] = None
    ) -> bool:
        """
        Send subscription request for ATM strike options.

        Args:
            strike: ATM strike price (e.g., 24500)
            expiry: Expiry date string (e.g., "25Nov2025")
            option_types: List of option types ["CE", "PE"], default both

        Returns:
            bool: True if request sent successfully
        """
        if option_types is None:
            option_types = ["CE", "PE"]

        try:
            request = {
                "action": "subscribe",
                "expiry": expiry,
                "atm_strike": strike,
                "option_types": option_types,
                "timestamp": datetime.now().isoformat()
            }

            # Publish to subscriptions stream
            self.client.publish(
                stream=self.control_channel,
                data=request
            )

            # Track subscription
            self._subscribed.add((strike, expiry))

            if self.logger:
                self.logger.info(
                    f"[SUBSCRIBE] Sent request: Strike={strike}, Expiry={expiry}, Types={option_types}"
                )

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Subscription request failed: {e}")
            return False

    def send_unsubscription_request(self, strike: int, expiry: str) -> bool:
        """Send unsubscription request."""
        try:
            request = {
                "action": "unsubscribe",
                "expiry": expiry,
                "atm_strike": strike,
                "timestamp": datetime.now().isoformat()
            }

            self.client.publish(
                stream=self.control_channel,
                data=request
            )

            self._subscribed.discard((strike, expiry))

            if self.logger:
                self.logger.info(f"[UNSUBSCRIBE] Strike={strike}, Expiry={expiry}")

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Unsubscription request failed: {e}")
            return False

    def is_subscribed(self, strike: int, expiry: str) -> bool:
        """Check if specific strike is subscribed."""
        return (strike, expiry) in self._subscribed

    def get_subscribed_strikes(self) -> List[dict]:
        """Get list of subscribed strikes."""
        return [
            {"strike": strike, "expiry": expiry}
            for strike, expiry in self._subscribed
        ]

    def clear_subscriptions(self):
        """Clear all tracked subscriptions."""
        self._subscribed.clear()


def round_to_strike(value: float, strike_step: int) -> int:
    """Round price to nearest strike."""
    return int(round(value / strike_step) * strike_step)
