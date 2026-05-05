"""
Connection Wrapper - Redis Connection Lifecycle
================================================

Single source of truth for:
- Connection management
- Health checking
- Reconnection logic
"""

import time
import redis
from typing import Optional
from dataclasses import dataclass

from src.shared.error_management import (
    RedisConnectionException,
    log_exception,
)


@dataclass
class ConnectionConfig:
    """Connection configuration"""
    host: str = "localhost"
    port: int = 6379
    db: int = 0
    password: Optional[str] = None
    socket_timeout: float = 5.0
    socket_connect_timeout: float = 5.0
    retry_on_timeout: bool = True
    max_connections: int = 10
    decode_responses: bool = True


class ConnectionWrapper:
    """
    Redis Connection Wrapper

    Handles:
    - Connection pooling
    - Health checks with latency
    - Auto-reconnect on failure
    - Graceful disconnect
    """

    def __init__(
        self,
        host: str = "localhost",
        port: int = 6379,
        db: int = 0,
        password: Optional[str] = None,
        logger=None
    ):
        self.config = ConnectionConfig(
            host=host,
            port=port,
            db=db,
            password=password
        )
        self.logger = logger
        self._client: Optional[redis.Redis] = None
        self._pool: Optional[redis.ConnectionPool] = None
        self._connected = False

    def connect(self) -> redis.Redis:
        """
        Connect to Redis with connection pooling

        Returns:
            Redis client instance
        """
        if self._connected and self._client:
            return self._client

        try:
            # Create connection pool
            self._pool = redis.ConnectionPool(
                host=self.config.host,
                port=self.config.port,
                db=self.config.db,
                password=self.config.password,
                socket_timeout=self.config.socket_timeout,
                socket_connect_timeout=self.config.socket_connect_timeout,
                retry_on_timeout=self.config.retry_on_timeout,
                max_connections=self.config.max_connections,
                decode_responses=self.config.decode_responses
            )

            # Create client
            self._client = redis.Redis(connection_pool=self._pool)

            # Verify connection
            self._client.ping()
            self._connected = True

            if self.logger:
                self.logger.info(f"Connected to Redis: {self.config.host}:{self.config.port}")

            return self._client

        except redis.ConnectionError as e:
            self._connected = False
            if self.logger:
                self.logger.error(f"Failed to connect to Redis: {e}")
            raise RedisConnectionException(
                host=self.config.host,
                port=self.config.port,
                message=f"Failed to connect to Redis: {e}"
            )

    def disconnect(self) -> None:
        """Disconnect from Redis and cleanup"""
        if self._client:
            try:
                self._client.close()
            except Exception:
                pass

        if self._pool:
            try:
                self._pool.disconnect()
            except Exception:
                pass

        self._client = None
        self._pool = None
        self._connected = False

        if self.logger:
            self.logger.info("Disconnected from Redis")

    def reconnect(self, max_retries: int = 3, delay: float = 1.0) -> bool:
        """
        Reconnect to Redis with retries

        Args:
            max_retries: Maximum reconnection attempts
            delay: Delay between retries in seconds

        Returns:
            True if reconnected, False otherwise
        """
        self.disconnect()

        for attempt in range(max_retries):
            try:
                self.connect()
                if self.logger:
                    self.logger.info(f"Reconnected to Redis (attempt {attempt + 1})")
                return True
            except redis.ConnectionError:
                if self.logger:
                    self.logger.warning(f"Reconnect attempt {attempt + 1} failed")
                time.sleep(delay)

        if self.logger:
            self.logger.error(f"Failed to reconnect after {max_retries} attempts")
        return False

    def health_check(self) -> dict:
        """
        Check Redis connection health with latency

        Returns:
            Dict with healthy status and latency_ms
        """
        if not self._client:
            return {"healthy": False, "latency_ms": -1, "error": "Not connected"}

        try:
            start = time.perf_counter()
            self._client.ping()
            latency_ms = (time.perf_counter() - start) * 1000

            return {
                "healthy": True,
                "latency_ms": round(latency_ms, 2),
                "host": self.config.host,
                "port": self.config.port
            }

        except redis.ConnectionError as e:
            self._connected = False
            return {"healthy": False, "latency_ms": -1, "error": str(e)}

    def is_connected(self) -> bool:
        """Check if connected"""
        if not self._connected or not self._client:
            return False
        try:
            self._client.ping()
            return True
        except:
            self._connected = False
            return False

    def get_client(self) -> Optional[redis.Redis]:
        """Get raw Redis client (for advanced operations)"""
        return self._client

    @property
    def client(self) -> redis.Redis:
        """Get Redis client, connect if needed"""
        if not self._client:
            self.connect()
        return self._client
