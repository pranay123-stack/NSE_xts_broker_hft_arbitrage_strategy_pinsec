"""Config loader - Single responsibility: Load position manager config."""

from src.shared.config import Config


class PositionManagerConfig:
    """Position Manager process configuration."""

    # Redis streams
    STREAM_POSITION_UPDATES: str = "xts:position_updates"
    CONSUMER_GROUP: str = "position_group"

    # Redis connection
    REDIS_HOST: str = Config.redis_settings.HOST
    REDIS_PORT: int = Config.redis_settings.PORT

    # Database (use TimescaleDB section)
    DB_HOST: str = Config.TimescaleDB.HOST
    DB_PORT: int = Config.TimescaleDB.PORT
    DB_NAME: str = Config.TimescaleDB.DATABASE
    DB_USER: str = Config.TimescaleDB.USER
    DB_PASSWORD: str = Config.TimescaleDB.PASSWORD

    # Processing
    BLOCK_MS: int = 100
    PERSIST_INTERVAL: int = 60  # seconds
