"""
Base Logger
===========
Abstract base class for all loggers.

Provides core logging infrastructure that specialized
loggers can extend.
"""

import threading
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path
from typing import Optional, List

from .config import LogLevel, LogConfig
from .handlers import ConsoleHandler, FileHandler


class BaseLogger(ABC):
    """
    Abstract base logger class.

    Provides:
        - Thread-safe logging infrastructure
        - Handler management (console, file)
        - Level filtering
        - Timestamp generation

    Subclasses must implement:
        - component property (normalized component name)
    """

    def __init__(self, config: Optional[LogConfig] = None):
        """
        Initialize base logger.

        Args:
            config: Logger configuration (uses defaults if None)
        """
        self._lock = threading.Lock()
        self._config = config or LogConfig()
        self._handlers: List = []

        # Initialize handlers based on config
        if self._config.enable_console:
            self._handlers.append(
                ConsoleHandler(use_colors=self._config.use_colors)
            )

        if self._config.enable_file:
            self._handlers.append(
                FileHandler(
                    log_dir=self._config.log_dir,
                    component=self.component,
                    immediate_flush=self._config.immediate_flush
                )
            )

    @property
    @abstractmethod
    def component(self) -> str:
        """Get normalized component name"""
        pass

    def _should_log(self, level: LogLevel) -> bool:
        """Check if level meets minimum threshold"""
        return level >= self._config.level

    def _write(
        self,
        level: LogLevel,
        message: str,
        redis_flow: Optional[str] = None
    ):
        """
        Write to all handlers (thread-safe).

        Args:
            level: Log level
            message: Log message
            redis_flow: Optional Redis flow indicator
        """
        if not self._should_log(level):
            return

        timestamp = datetime.now()

        with self._lock:
            for handler in self._handlers:
                handler.write(
                    timestamp,
                    self.component,
                    level.value,
                    message,
                    redis_flow
                )

    # =========================================================================
    # STANDARD LOG METHODS
    # =========================================================================

    def debug(self, message: str):
        """Log debug message"""
        self._write(LogLevel.DEBUG, message)

    def info(self, message: str):
        """Log info message"""
        self._write(LogLevel.INFO, message)

    def warning(self, message: str):
        """Log warning message"""
        self._write(LogLevel.WARNING, message)

    def warn(self, message: str):
        """Alias for warning"""
        self.warning(message)

    def error(self, message: str):
        """Log error message"""
        self._write(LogLevel.ERROR, message)

    def critical(self, message: str):
        """Log critical message"""
        self._write(LogLevel.CRITICAL, message)

    # =========================================================================
    # LIFECYCLE
    # =========================================================================

    @property
    def log_file(self) -> Optional[Path]:
        """Get current log file path"""
        for handler in self._handlers:
            if isinstance(handler, FileHandler):
                return handler.file_path
        return None

    def close(self):
        """Close all handlers"""
        with self._lock:
            for handler in self._handlers:
                handler.close()
            self._handlers.clear()


__all__ = ['BaseLogger']
