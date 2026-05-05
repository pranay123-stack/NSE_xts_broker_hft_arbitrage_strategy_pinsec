"""Config loader - Single responsibility: Load market data config."""

from src.shared.config import Config


class MarketDataConfig:
    """Market Data process configuration."""

    # XTS API
    API_KEY: str = Config.xts_api.market_data.API_KEY
    API_SECRET: str = Config.xts_api.market_data.API_SECRET
    SOURCE: str = Config.xts_api.market_data.SOURCE
    BASE_URL: str = Config.xts_api.market_data.URL  # Config uses 'URL' not 'BASE_URL'

    # Redis streams
    STREAM_TICKS: str = "xts:ticks"
    STREAM_SUBSCRIPTIONS: str = "xts:subscriptions"
    CONSUMER_GROUP: str = "market_data_group"

    # Redis connection (config uses redis_settings)
    REDIS_HOST: str = Config.redis_settings.HOST
    REDIS_PORT: int = Config.redis_settings.PORT

    # Processing
    BLOCK_MS: int = 100
    BATCH_SIZE: int = 100

    # Default subscription (auto-subscribe at startup)
    DEFAULT_FUTURES_ID: int = Config.xts_api.market_data.DEFAULT_FUTURES_ID
    AUTO_SUBSCRIBE: bool = True
    BROADCAST_MODE: str = Config.xts_api.market_data.BROADCAST_MODE

    # Tick storage configuration (from market_data.yaml)
    @classmethod
    def _get_tick_storage_config(cls) -> dict:
        """Get tick storage config from YAML."""
        try:
            return {
                "enable_storage": Config.market_data.tick_storage.enable_storage,
                "base_path": Config.market_data.tick_storage.base_path,
                "format": Config.market_data.tick_storage.format,
                "compression": Config.market_data.tick_storage.compression,
                "batch_size": Config.market_data.tick_storage.batch_size,
                "flush_interval_seconds": Config.market_data.tick_storage.flush_interval_seconds,
                "partition_by_instrument": Config.market_data.tick_storage.partition_by_instrument,
                "partition_by_date": Config.market_data.tick_storage.partition_by_date,
                "retention_days": Config.market_data.tick_storage.retention_days,
                "async_writes": Config.market_data.tick_storage.async_writes,
            }
        except (AttributeError, KeyError):
            # Config not found, return defaults with storage disabled
            return {"enable_storage": False}

    TICK_STORAGE: dict = None  # Will be set at class initialization

# Initialize TICK_STORAGE after class definition
MarketDataConfig.TICK_STORAGE = MarketDataConfig._get_tick_storage_config()
