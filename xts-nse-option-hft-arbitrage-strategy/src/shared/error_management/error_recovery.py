"""
Error Recovery
==============
Recovery strategies for different error types.
"""

import time
from enum import Enum
from typing import Optional, Callable, Dict, Type, Any
from dataclasses import dataclass, field

from .exceptions import (
    HFTException,
    BrokerException, BrokerAuthException, BrokerNetworkException,
    BrokerRateLimitException, BrokerOrderException,
    RedisException, RedisConnectionException, RedisTimeoutException,
    DatabaseException, DatabaseConnectionException,
    ValidationException, RiskException,
    ConfigException, SystemException,
)


class RecoveryAction(Enum):
    """Recovery actions for error handling"""
    RETRY = "retry"           # Retry the operation
    RETRY_WITH_BACKOFF = "retry_with_backoff"  # Retry with exponential backoff
    RECONNECT = "reconnect"   # Reconnect to service
    REAUTHENTICATE = "reauthenticate"  # Re-authenticate
    SKIP = "skip"             # Skip this item, continue processing
    ALERT = "alert"           # Alert and continue
    HALT = "halt"             # Stop processing
    FALLBACK = "fallback"     # Use fallback behavior
    LOG_ONLY = "log_only"     # Just log, don't take action


@dataclass
class RecoveryStrategy:
    """
    Recovery strategy configuration for an exception type.

    Attributes:
        action: Primary recovery action
        max_retries: Maximum retry attempts
        backoff_base: Base backoff time in seconds
        backoff_max: Maximum backoff time
        alert_threshold: Number of errors before alerting
        cooldown_seconds: Cooldown period after max retries
        fallback_action: Action to take if recovery fails
    """
    action: RecoveryAction = RecoveryAction.LOG_ONLY
    max_retries: int = 3
    backoff_base: float = 1.0
    backoff_max: float = 30.0
    alert_threshold: int = 5
    cooldown_seconds: float = 60.0
    fallback_action: RecoveryAction = RecoveryAction.HALT
    custom_handler: Optional[Callable[[Exception], bool]] = None


# Default recovery strategies for each exception type
DEFAULT_STRATEGIES: Dict[Type[Exception], RecoveryStrategy] = {
    # Broker exceptions
    BrokerAuthException: RecoveryStrategy(
        action=RecoveryAction.REAUTHENTICATE,
        max_retries=3,
        backoff_base=2.0,
        fallback_action=RecoveryAction.HALT,
    ),
    BrokerNetworkException: RecoveryStrategy(
        action=RecoveryAction.RETRY_WITH_BACKOFF,
        max_retries=5,
        backoff_base=1.0,
        backoff_max=30.0,
        fallback_action=RecoveryAction.ALERT,
    ),
    BrokerRateLimitException: RecoveryStrategy(
        action=RecoveryAction.RETRY_WITH_BACKOFF,
        max_retries=3,
        backoff_base=5.0,  # Rate limits need longer backoff
        backoff_max=60.0,
        fallback_action=RecoveryAction.ALERT,
    ),
    BrokerOrderException: RecoveryStrategy(
        action=RecoveryAction.LOG_ONLY,  # Don't retry rejected orders
        max_retries=0,
        fallback_action=RecoveryAction.ALERT,
    ),

    # Redis exceptions
    RedisConnectionException: RecoveryStrategy(
        action=RecoveryAction.RECONNECT,
        max_retries=5,
        backoff_base=1.0,
        backoff_max=30.0,
        fallback_action=RecoveryAction.HALT,
    ),
    RedisTimeoutException: RecoveryStrategy(
        action=RecoveryAction.RETRY_WITH_BACKOFF,
        max_retries=3,
        backoff_base=0.5,
        fallback_action=RecoveryAction.ALERT,
    ),

    # Database exceptions
    DatabaseConnectionException: RecoveryStrategy(
        action=RecoveryAction.RECONNECT,
        max_retries=5,
        backoff_base=2.0,
        backoff_max=60.0,
        fallback_action=RecoveryAction.HALT,
    ),

    # Validation exceptions - don't retry
    ValidationException: RecoveryStrategy(
        action=RecoveryAction.SKIP,
        max_retries=0,
        fallback_action=RecoveryAction.LOG_ONLY,
    ),

    # Risk exceptions - alert immediately
    RiskException: RecoveryStrategy(
        action=RecoveryAction.ALERT,
        max_retries=0,
        alert_threshold=1,
        fallback_action=RecoveryAction.HALT,
    ),

    # Config exceptions - halt
    ConfigException: RecoveryStrategy(
        action=RecoveryAction.HALT,
        max_retries=0,
        fallback_action=RecoveryAction.HALT,
    ),

    # System exceptions
    SystemException: RecoveryStrategy(
        action=RecoveryAction.ALERT,
        max_retries=0,
        fallback_action=RecoveryAction.HALT,
    ),

    # Default for unknown exceptions
    Exception: RecoveryStrategy(
        action=RecoveryAction.LOG_ONLY,
        max_retries=1,
        fallback_action=RecoveryAction.ALERT,
    ),
}


class RecoveryManager:
    """
    Manages error recovery based on configured strategies.

    Usage:
        recovery = RecoveryManager(logger=logger)

        try:
            call_broker()
        except BrokerException as e:
            result = recovery.handle(e)
            if result.should_retry:
                time.sleep(result.retry_after)
                # Retry...
    """

    def __init__(
        self,
        strategies: Optional[Dict[Type[Exception], RecoveryStrategy]] = None,
        logger=None,
        component: str = "",
    ):
        self.strategies = strategies or DEFAULT_STRATEGIES.copy()
        self.logger = logger
        self.component = component

        # Track error counts for alerting
        self._error_counts: Dict[str, int] = {}
        self._cooldowns: Dict[str, float] = {}

    def get_strategy(self, exception: Exception) -> RecoveryStrategy:
        """Get recovery strategy for an exception"""
        # Check exact type match first
        exc_type = type(exception)
        if exc_type in self.strategies:
            return self.strategies[exc_type]

        # Check parent classes
        for cls in exc_type.__mro__:
            if cls in self.strategies:
                return self.strategies[cls]

        # Return default
        return self.strategies.get(Exception, RecoveryStrategy())

    def handle(
        self,
        exception: Exception,
        attempt: int = 0,
        context: Optional[Dict[str, Any]] = None,
    ) -> 'RecoveryResult':
        """
        Handle an exception and return recovery instructions.

        Args:
            exception: The exception to handle
            attempt: Current attempt number (0-based)
            context: Optional context data

        Returns:
            RecoveryResult with instructions
        """
        strategy = self.get_strategy(exception)
        error_key = type(exception).__name__

        # Update error count
        self._error_counts[error_key] = self._error_counts.get(error_key, 0) + 1

        # Check cooldown
        if error_key in self._cooldowns:
            if time.time() < self._cooldowns[error_key]:
                return RecoveryResult(
                    action=RecoveryAction.HALT,
                    should_retry=False,
                    message=f"In cooldown period for {error_key}",
                )

        # Log the error
        if self.logger:
            self.logger.error(
                f"[{self.component}] {error_key}: {exception} (attempt {attempt + 1})"
            )

        # Check if we should alert
        should_alert = self._error_counts[error_key] >= strategy.alert_threshold
        if should_alert and self.logger:
            self.logger.error(
                f"[ALERT] [{self.component}] {error_key} threshold reached: "
                f"{self._error_counts[error_key]} errors"
            )

        # Determine action
        if attempt >= strategy.max_retries:
            # Max retries exceeded
            if strategy.cooldown_seconds > 0:
                self._cooldowns[error_key] = time.time() + strategy.cooldown_seconds

            return RecoveryResult(
                action=strategy.fallback_action,
                should_retry=False,
                message=f"Max retries ({strategy.max_retries}) exceeded for {error_key}",
                should_alert=should_alert,
            )

        # Calculate backoff if needed
        retry_after = 0.0
        if strategy.action == RecoveryAction.RETRY_WITH_BACKOFF:
            retry_after = min(
                strategy.backoff_base * (2 ** attempt),
                strategy.backoff_max
            )

        # Check rate limit exception for retry_after
        if isinstance(exception, BrokerRateLimitException) and exception.retry_after:
            retry_after = max(retry_after, exception.retry_after)

        return RecoveryResult(
            action=strategy.action,
            should_retry=strategy.action in (
                RecoveryAction.RETRY,
                RecoveryAction.RETRY_WITH_BACKOFF,
                RecoveryAction.RECONNECT,
                RecoveryAction.REAUTHENTICATE,
            ),
            retry_after=retry_after,
            attempt=attempt + 1,
            max_retries=strategy.max_retries,
            should_alert=should_alert,
        )

    def reset_error_count(self, error_type: str):
        """Reset error count for a specific error type"""
        if error_type in self._error_counts:
            self._error_counts[error_type] = 0

    def reset_all(self):
        """Reset all error counts and cooldowns"""
        self._error_counts.clear()
        self._cooldowns.clear()


@dataclass
class RecoveryResult:
    """Result of recovery handling"""
    action: RecoveryAction
    should_retry: bool = False
    retry_after: float = 0.0
    attempt: int = 0
    max_retries: int = 0
    message: str = ""
    should_alert: bool = False

    @property
    def is_final(self) -> bool:
        """Whether this is the final attempt"""
        return self.attempt >= self.max_retries


def with_recovery(
    func: Callable,
    recovery_manager: RecoveryManager,
    *args,
    max_retries: int = 3,
    **kwargs
) -> Any:
    """
    Execute a function with automatic recovery handling.

    Args:
        func: Function to execute
        recovery_manager: RecoveryManager instance
        *args: Positional arguments for func
        max_retries: Override max retries
        **kwargs: Keyword arguments for func

    Returns:
        Function result on success

    Raises:
        Last exception on failure after all retries
    """
    last_exception = None

    for attempt in range(max_retries + 1):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            last_exception = e
            result = recovery_manager.handle(e, attempt=attempt)

            if not result.should_retry:
                raise

            if result.retry_after > 0:
                time.sleep(result.retry_after)

    raise last_exception


__all__ = [
    'RecoveryAction',
    'RecoveryStrategy',
    'RecoveryManager',
    'RecoveryResult',
    'DEFAULT_STRATEGIES',
    'with_recovery',
]
