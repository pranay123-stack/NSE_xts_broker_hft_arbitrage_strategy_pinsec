"""Handler - Single responsibility: Main loop coordination."""

import time
import requests
from typing import Optional
from src.shared.redis import HFTClient
from src.shared.error_management import log_exception, RedisConnectionException
from src.shared.xts_marketdata_login import XTSMarketDataClientManager
from .config import MarketDataConfig
from .tick import Tick
from .tick_publisher import TickPublisher
from .subscription_manager import SubscriptionManager
from .xts_websocket import XTSWebSocket
from .infrastructure.storage import TickStorageService, StorageConfig


class MarketDataHandler:
    """Main handler - coordinates all components."""

    def __init__(self, logger=None):
        self.logger = logger
        self.running = False

        # Components (initialized in start)
        self.client: Optional[HFTClient] = None
        self.websocket: Optional[XTSWebSocket] = None
        self.tick_publisher: Optional[TickPublisher] = None
        self.subscription_manager: Optional[SubscriptionManager] = None
        self.tick_storage: Optional[TickStorageService] = None
        self.xts_client = None  # XTS API client for subscriptions

    def start(self) -> None:
        """Start market data handler."""
        if self.logger:
            self.logger.info("=" * 60)
            self.logger.info("STARTING MARKET DATA")
            self.logger.info("=" * 60)

        # Initialize Redis client
        self.client = HFTClient(
            host=MarketDataConfig.REDIS_HOST,
            port=MarketDataConfig.REDIS_PORT,
            process_name="market_data",
            logger=self.logger
        )

        # Initialize WebSocket
        self.websocket = XTSWebSocket(
            on_tick=self._on_tick,
            logger=self.logger
        )

        # Authenticate and connect
        token, user_id = self._authenticate()
        if not token:
            raise RuntimeError("XTS authentication failed")

        if not self.websocket.connect(token, user_id):
            raise RuntimeError("XTS WebSocket connection failed")

        # Initialize components
        self.tick_publisher = TickPublisher(self.client, self.logger)
        self.subscription_manager = SubscriptionManager(
            self.client, self.websocket, self.logger, self.xts_client
        )

        # Initialize tick storage (for local file persistence)
        self._init_tick_storage()

        # Create consumer group
        self.client.create_consumer_group(
            MarketDataConfig.STREAM_SUBSCRIPTIONS,
            MarketDataConfig.CONSUMER_GROUP
        )

        # Auto-subscribe to default futures instrument
        if MarketDataConfig.AUTO_SUBSCRIBE and MarketDataConfig.DEFAULT_FUTURES_ID:
            self._auto_subscribe()

        # Start main loop
        self.running = True
        self._run()

    def stop(self) -> None:
        """Stop market data handler."""
        if self.logger:
            self.logger.info("Stopping Market Data...")

        self.running = False

        if self.tick_storage:
            self.tick_storage.close()

        if self.websocket:
            self.websocket.disconnect()

        if self.client:
            self.client.graceful_shutdown()

        if self.logger:
            self.logger.info("Market Data stopped")

    def _run(self) -> None:
        """Main loop - consume subscription requests."""
        try:
            for subscription in self.subscription_manager.consume_requests():
                if not self.running:
                    break

                self.subscription_manager.process(subscription)

                # Heartbeat
                self.client.update_heartbeat()

        except KeyboardInterrupt:
            self.stop()

        except RedisConnectionException as e:
            log_exception(e, self.logger, component="MarketData", message="Redis connection lost")
            self.stop()

        except Exception as e:
            log_exception(e, self.logger, component="MarketData", message="Fatal error")
            self.stop()

    def _on_tick(self, data: dict) -> None:
        """Callback when tick received from XTS."""
        try:
            tick = Tick(
                instrument_id=data.get("ExchangeInstrumentID", 0),
                ltp=float(data.get("LastTradedPrice", 0)),
                bid=float(data.get("BidInfo", {}).get("Price", 0) if data.get("BidInfo") else 0),
                ask=float(data.get("AskInfo", {}).get("Price", 0) if data.get("AskInfo") else 0),
                bid_qty=int(data.get("BidInfo", {}).get("Size", 0) if data.get("BidInfo") else 0),
                ask_qty=int(data.get("AskInfo", {}).get("Size", 0) if data.get("AskInfo") else 0),
                volume=int(data.get("TotalTradedQuantity", 0)),
                timestamp=int(data.get("ExchangeTimeStamp", 0)),
                exchange="NSE" if data.get("ExchangeSegment") == 1 else "NFO"
            )

            self.tick_publisher.publish(tick)

            # Store tick to local file (parquet/pickle/csv)
            if self.tick_storage:
                self.tick_storage.store_tick(tick.to_dict())

        except Exception as e:
            if self.logger:
                self.logger.error(f"Tick processing error: {e}")

    def _auto_subscribe(self) -> None:
        """Auto-subscribe to default futures instrument at startup using XTS client."""
        try:
            futures_id = MarketDataConfig.DEFAULT_FUTURES_ID

            if not self.xts_client:
                if self.logger:
                    self.logger.error("XTS client not available for subscription")
                return

            # Use XTS client's send_subscription (REST API) - segment 2 = NFO
            instruments = [{"exchangeSegment": 2, "exchangeInstrumentID": futures_id}]
            response = self.xts_client.send_subscription(instruments, 1501)

            if response and response.get("type") == "success":
                self.subscription_manager.active_subscriptions.add(futures_id)
                if self.logger:
                    self.logger.info(f"Auto-subscribed to futures instrument: {futures_id}")
            else:
                if self.logger:
                    self.logger.error(f"Failed to auto-subscribe: {response}")

        except Exception as e:
            if self.logger:
                self.logger.error(f"Auto-subscribe error: {e}")

    def _authenticate(self) -> tuple:
        """Authenticate with XTS API using singleton client manager."""
        try:
            # Get singleton instance and initialize
            manager = XTSMarketDataClientManager.get_instance()
            success = manager.initialize()

            if not success:
                if self.logger:
                    self.logger.error("XTS Market Data login failed")
                return None, None

            # Get the authenticated client
            self.xts_client = manager.get_client()

            if not self.xts_client:
                if self.logger:
                    self.logger.error("Failed to get XTS client")
                return None, None

            # Get token and user_id from client
            token = getattr(self.xts_client, 'token', None)
            user_id = getattr(self.xts_client, 'userID', None)

            if self.logger:
                self.logger.info(f"XTS login successful - User={user_id}")

            return token, user_id

        except Exception as e:
            if self.logger:
                self.logger.error(f"Auth error: {e}")
            return None, None

    def _init_tick_storage(self) -> None:
        """Initialize tick storage service from config."""
        try:
            # Get storage config from MarketDataConfig
            storage_config_dict = getattr(MarketDataConfig, 'TICK_STORAGE', {})

            if not storage_config_dict.get('enable_storage', False):
                if self.logger:
                    self.logger.info("[TickStorage] Disabled via config")
                return

            # Build StorageConfig from dict
            storage_config = StorageConfig.from_dict(storage_config_dict)

            # Initialize storage service
            self.tick_storage = TickStorageService(
                config=storage_config,
                logger=self.logger
            )

            if self.logger:
                self.logger.info(
                    f"[TickStorage] Initialized - format={storage_config.format}, "
                    f"path={storage_config.base_path}"
                )

        except Exception as e:
            if self.logger:
                self.logger.warning(f"[TickStorage] Init failed (storage disabled): {e}")
            self.tick_storage = None
