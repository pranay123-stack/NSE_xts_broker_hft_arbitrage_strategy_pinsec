"""
HFT Logger
==========
Main logger class for XTS HFT System.

Extends BaseLogger with HFT-specific features:
- Redis flow logging (send/receive)
- Component name normalization

Usage:
    from src.shared.logging import get_logger

    logger = get_logger("OMS")
    logger.info("Order placed")
    logger.error("Order failed")
    logger.redis_send("stream:orders", {"order_id": "123"})
    logger.redis_receive("stream:fills", {"fill_id": "456"})
"""

import json
from typing import Optional, Any

from .base import BaseLogger
from .config import LogLevel, LogConfig, normalize_component


class HFTLogger(BaseLogger):
    """
    High-Frequency Trading Logger

    Extends BaseLogger with:
        - Redis flow logging (send/receive with colored arrows)
        - Component name normalization
        - HFT-specific utilities
    """

    def __init__(
        self,
        component: str,
        config: Optional[LogConfig] = None
    ):
        """
        Initialize HFT Logger

        Args:
            component: Component name (normalized automatically)
            config: Logger configuration (uses defaults if None)
        """
        # Normalize component name BEFORE calling super().__init__
        # because BaseLogger needs self.component for FileHandler
        self._component = normalize_component(component)

        # Initialize base logger
        super().__init__(config)

    @property
    def component(self) -> str:
        """Get normalized component name"""
        return self._component

    # =========================================================================
    # OVERRIDE BASE METHODS TO SUPPORT redis_flow PARAMETER
    # =========================================================================

    def debug(self, message: str, redis_flow: Optional[str] = None):
        """Log debug message"""
        self._write(LogLevel.DEBUG, message, redis_flow)

    def info(self, message: str, redis_flow: Optional[str] = None):
        """Log info message"""
        self._write(LogLevel.INFO, message, redis_flow)

    def warning(self, message: str, redis_flow: Optional[str] = None):
        """Log warning message"""
        self._write(LogLevel.WARNING, message, redis_flow)

    def warn(self, message: str, redis_flow: Optional[str] = None):
        """Alias for warning"""
        self.warning(message, redis_flow)

    def error(self, message: str, redis_flow: Optional[str] = None):
        """Log error message"""
        self._write(LogLevel.ERROR, message, redis_flow)

    def critical(self, message: str, redis_flow: Optional[str] = None):
        """Log critical message"""
        self._write(LogLevel.CRITICAL, message, redis_flow)

    # =========================================================================
    # REDIS FLOW LOGGING (HFT-SPECIFIC)
    # =========================================================================

    def redis_send(self, channel: str, data: Any):
        """
        Log Redis send operation.

        Format: [component→channel] data
        Color: Green

        Args:
            channel: Redis channel/stream name
            data: Data being sent (dict/list will be JSON serialized)
        """
        data_str = json.dumps(data) if isinstance(data, (dict, list)) else str(data)
        redis_flow = f"{self.component}→{channel}"
        self.info(data_str, redis_flow)

    def redis_receive(self, channel: str, data: Any):
        """
        Log Redis receive operation.

        Format: [channel→component] data
        Color: Cyan

        Args:
            channel: Redis channel/stream name
            data: Data received (dict/list will be JSON serialized)
        """
        data_str = json.dumps(data) if isinstance(data, (dict, list)) else str(data)
        redis_flow = f"{channel}→{self.component}"
        self.info(data_str, redis_flow)

    # =========================================================================
    # UTILITY METHODS
    # =========================================================================

    def log_sub_operation(
        self,
        operation: str,
        message: str,
        level: str = "INFO"
    ):
        """
        Log sub-operation.

        Args:
            operation: Operation name
            message: Log message
            level: Log level string
        """
        full_message = f"{operation}: {message}"
        level_upper = level.upper()

        if level_upper == "ERROR":
            self.error(full_message)
        elif level_upper == "WARNING":
            self.warning(full_message)
        elif level_upper == "DEBUG":
            self.debug(full_message)
        else:
            self.info(full_message)

    def __repr__(self) -> str:
        return f"HFTLogger({self.component})"


__all__ = ['HFTLogger']
