"""Subscription Manager - Single responsibility: Handle subscribe/unsubscribe requests."""

from typing import Set, Generator, Dict, Optional
from src.shared.redis import HFTClient
from .subscription import Subscription, SubscriptionAction
from .xts_websocket import XTSWebSocket
from .config import MarketDataConfig


class SubscriptionManager:
    """Manages instrument subscriptions."""

    def __init__(self, client: HFTClient, websocket: XTSWebSocket, logger=None, xts_client=None):
        self.client = client
        self.websocket = websocket
        self.logger = logger
        self.xts_client = xts_client  # XTS API client for instrument lookups
        self.active_subscriptions: Set[int] = set()
        self.active_options: Dict[str, int] = {}  # Track CE/PE instrument IDs

    def consume_requests(self) -> Generator[Subscription, None, None]:
        """Consume subscription requests from Redis."""
        for message in self.client.consume(
            stream=MarketDataConfig.STREAM_SUBSCRIPTIONS,
            group=MarketDataConfig.CONSUMER_GROUP,
            recover_pending=True
        ):
            try:
                subscription = Subscription.from_dict(message.data)
                yield subscription
                self.client.ack(message, MarketDataConfig.CONSUMER_GROUP)

            except Exception as e:
                if self.logger:
                    self.logger.error(f"Invalid subscription message: {e}")

    def process(self, subscription: Subscription) -> bool:
        """Process a subscription request."""
        if subscription.action == SubscriptionAction.SUBSCRIBE:
            # Handle ATM strike format (from strategy)
            if subscription.is_atm_format:
                return self._subscribe_atm_options(
                    subscription.atm_strike,
                    subscription.expiry,
                    subscription.option_types or ["CE", "PE"]
                )
            # Handle direct instrument IDs format
            elif subscription.instrument_ids:
                return self._subscribe(subscription.instrument_ids, subscription.exchange)
            return False
        else:
            if subscription.instrument_ids:
                return self._unsubscribe(subscription.instrument_ids, subscription.exchange)
            else:
                return self._unsubscribe_all_options()

    def _subscribe_atm_options(self, strike: int, expiry: str, option_types: list) -> bool:
        """Subscribe to ATM strike options by looking up instrument IDs."""
        if not self.xts_client:
            if self.logger:
                self.logger.error("XTS client not available for ATM subscription")
            return False

        if self.logger:
            self.logger.info(f"[RECV <- xts:subscriptions] Subscribe: Strike={strike}, Expiry={expiry}, Types={option_types}")

        # Unsubscribe from old options first
        self._unsubscribe_all_options()

        instrument_ids = []

        for opt_type in option_types:
            instrument_id = self._get_option_instrument_id(expiry, strike, opt_type)
            if instrument_id:
                key = f"nifty_{opt_type.lower()}"
                self.active_options[key] = instrument_id
                instrument_ids.append(instrument_id)
                if self.logger:
                    self.logger.info(f"[LOOKUP] {opt_type} {strike} -> ID={instrument_id}")

        if instrument_ids:
            # Subscribe via WebSocket
            success = self.websocket.subscribe(instrument_ids, "NFO")
            if success:
                self.active_subscriptions.update(instrument_ids)
                # Publish option IDs to Redis for Strategy to use
                self._publish_option_ids(strike)
                if self.logger:
                    self.logger.info(f"[SUBSCRIBED] {len(instrument_ids)} options for ATM={strike}")
            return success

        return False

    def _publish_option_ids(self, strike: int) -> None:
        """Publish current option instrument IDs to Redis for Strategy."""
        try:
            option_data = {
                "strike": strike,
                "call_id": self.active_options.get("nifty_ce", 0),
                "put_id": self.active_options.get("nifty_pe", 0),
            }
            # Store in Redis hash for Strategy to read
            self.client.redis.hset("xts:options:current", mapping={
                "strike": str(strike),
                "call_id": str(option_data["call_id"]),
                "put_id": str(option_data["put_id"]),
            })
            if self.logger:
                self.logger.info(f"[PUBLISH] Option IDs to Redis: CE={option_data['call_id']}, PE={option_data['put_id']}")
        except Exception as e:
            if self.logger:
                self.logger.error(f"Failed to publish option IDs: {e}")

    def _get_option_instrument_id(self, expiry: str, strike: int, option_type: str) -> Optional[int]:
        """Fetch instrument ID for option contract from XTS API."""
        try:
            response = self.xts_client.get_option_symbol(
                exchangeSegment=2,  # NFO
                series="OPTIDX",
                symbol="NIFTY",
                expiryDate=expiry,
                optionType=option_type,
                strikePrice=int(strike)
            )
            if response.get("type") == "success" and response.get("result"):
                instrument_id = response["result"][0]["ExchangeInstrumentID"]
                return instrument_id
        except Exception as e:
            if self.logger:
                self.logger.error(f"Error fetching {option_type} ID: {e}")
        return None

    def _unsubscribe_all_options(self) -> bool:
        """Unsubscribe from all active option contracts."""
        if not self.active_options:
            return True

        try:
            instrument_ids = list(self.active_options.values())
            success = self.websocket.unsubscribe(instrument_ids, "NFO")
            if success:
                self.active_subscriptions.difference_update(instrument_ids)
                if self.logger:
                    self.logger.info(f"[UNSUBSCRIBED] {len(instrument_ids)} options")
            self.active_options.clear()
            return success
        except Exception as e:
            if self.logger:
                self.logger.error(f"Unsubscribe error: {e}")
            return False

    def _subscribe(self, instrument_ids: list, exchange: str) -> bool:
        """Subscribe to instruments."""
        new_ids = [i for i in instrument_ids if i not in self.active_subscriptions]

        if not new_ids:
            return True

        success = self.websocket.subscribe(new_ids, exchange)

        if success:
            self.active_subscriptions.update(new_ids)
            if self.logger:
                self.logger.info(f"Subscribed: {len(new_ids)} instruments")

        return success

    def _unsubscribe(self, instrument_ids: list, exchange: str) -> bool:
        """Unsubscribe from instruments."""
        existing_ids = [i for i in instrument_ids if i in self.active_subscriptions]

        if not existing_ids:
            return True

        success = self.websocket.unsubscribe(existing_ids, exchange)

        if success:
            self.active_subscriptions.difference_update(existing_ids)
            if self.logger:
                self.logger.info(f"Unsubscribed: {len(existing_ids)} instruments")

        return success

    def get_active_count(self) -> int:
        return len(self.active_subscriptions)

    def get_active_options(self) -> Dict[str, int]:
        """Get currently active option subscriptions."""
        return self.active_options.copy()
