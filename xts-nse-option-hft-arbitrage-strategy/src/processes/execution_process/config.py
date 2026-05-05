"""Config loader - Single responsibility: Load execution config."""

from src.shared.config import Config


class ExecutionConfig:
    """Execution process configuration."""

    # XTS API
    API_KEY: str = Config.xts_api.interactive.API_KEY
    API_SECRET: str = Config.xts_api.interactive.API_SECRET
    SOURCE: str = Config.xts_api.interactive.SOURCE
    BASE_URL: str = Config.xts_api.interactive.URL

    # Redis streams
    STREAM_EXECUTION_REQUESTS: str = "xts:execution_requests"
    STREAM_EXECUTION_RESPONSES: str = "xts:execution_responses"
    CONSUMER_GROUP: str = "execution_group"

    # Redis connection
    REDIS_HOST: str = Config.redis_settings.HOST
    REDIS_PORT: int = Config.redis_settings.PORT

    # Execution params
    ORDER_TYPE: str = "LIMIT"
    PRODUCT_TYPE: str = "NRML"
    TIME_IN_FORCE: str = "DAY"
    TIMEOUT_SECONDS: int = 30
