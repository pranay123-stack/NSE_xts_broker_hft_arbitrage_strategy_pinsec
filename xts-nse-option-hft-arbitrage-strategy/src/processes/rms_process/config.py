"""Config loader - Single responsibility: Load RMS config."""

from src.shared.config import Config


class RMSConfig:
    """RMS process configuration."""

    # Risk limits (from rms.yaml - merged at top level)
    MAX_POSITION_SIZE: int = Config.position_limits.max_position_per_instrument
    MAX_ORDER_VALUE: float = Config.order_limits.max_order_value
    MAX_DAILY_LOSS: float = Config.pnl_limits.max_daily_loss
    MAX_TRADE_LOSS: float = Config.pnl_limits.max_loss_per_trade
    MAX_ORDER_QUANTITY: int = Config.order_limits.max_order_size

    # Redis streams
    STREAM_RISK_REQUESTS: str = "xts:risk_requests"
    STREAM_RISK_RESPONSES: str = "xts:risk_responses"
    CONSUMER_GROUP: str = "rms_group"

    # Redis connection
    REDIS_HOST: str = Config.redis_settings.HOST
    REDIS_PORT: int = Config.redis_settings.PORT

    # Processing
    BLOCK_MS: int = 10
