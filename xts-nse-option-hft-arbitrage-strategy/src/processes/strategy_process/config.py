"""Config loader - Single responsibility: Load strategy config."""

from src.shared.config import Config


class StrategyConfig:
    """Strategy process configuration."""

    # Strategy params (from strategy.yaml - merged at top level)
    STRATEGY_ID: str = "PCP1"
    ENTRY_THRESHOLD: float = Config.strategy.entry.min_spread
    EXIT_THRESHOLD: float = Config.strategy.exit.profit_target
    MAX_POSITION_SIZE: int = Config.position_limits.max_position_per_instrument
    LOT_SIZE: int = Config.instrument.lot_size

    # Expiry (from instrument.yaml - merged at top level)
    EXPIRY: str = Config.instrument.expiry
    UNDERLYING: str = Config.instrument.name

    # Instrument params for dynamic subscription
    FUTURES_ID: int = Config.instrument.futures_id
    STRIKE_STEP: int = Config.instrument.strike_step

    # Redis streams
    STREAM_TICKS: str = "xts:ticks"
    STREAM_SUBSCRIPTIONS: str = "xts:subscriptions"
    STREAM_SIGNALS: str = "xts:signals"
    STREAM_STRATEGY_UPDATES: str = "xts:strategy_updates"
    CONSUMER_GROUP: str = "strategy_group"

    # Redis connection
    REDIS_HOST: str = Config.redis_settings.HOST
    REDIS_PORT: int = Config.redis_settings.PORT

    # Processing
    BLOCK_MS: int = 100
    STALE_TICK_MS: int = 5000
