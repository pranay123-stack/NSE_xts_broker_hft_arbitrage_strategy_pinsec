"""Config loader - Single responsibility: Load OMS config."""

from src.shared.config import Config


class OMSConfig:
    """OMS process configuration."""

    # Redis streams - Consume
    STREAM_SIGNALS: str = "xts:signals"
    STREAM_RISK_RESPONSES: str = "xts:risk_responses"
    STREAM_EXECUTION_RESPONSES: str = "xts:execution_responses"

    # Redis streams - Publish
    STREAM_RISK_REQUESTS: str = "xts:risk_requests"
    STREAM_EXECUTION_REQUESTS: str = "xts:execution_requests"
    STREAM_POSITION_UPDATES: str = "xts:position_updates"
    STREAM_STRATEGY_UPDATES: str = "xts:strategy_updates"

    # Consumer group
    CONSUMER_GROUP: str = "oms_group"

    # Redis connection
    REDIS_HOST: str = Config.redis_settings.HOST
    REDIS_PORT: int = Config.redis_settings.PORT

    # Processing
    BLOCK_MS: int = 10
    MAX_RETRIES: int = 3

    # Multi-leg settings
    DEFAULT_LOT_SIZE: int = 75  # Quantity per lot (NIFTY = 75)
    MAX_LEGS_PER_MULTILEG: int = 5  # Maximum legs in a multi-leg order
