"""
Error Handlers
==============
Decorators and utilities for consistent error handling.
"""

import time
import functools
import traceback
from typing import (
    Callable, TypeVar, Optional, Type, Tuple, Union,
    Any, Dict, List
)

from .exceptions import HFTException, BrokerException, RedisException, DatabaseException
from .error_context import build_error_context, get_error_tracker, ErrorContext


T = TypeVar('T')


def handle_errors(
    component: str = "",
    reraise: bool = True,
    log_traceback: bool = True,
    default_return: Any = None,
    exceptions: Tuple[Type[Exception], ...] = (Exception,),
    on_error: Optional[Callable[[Exception, ErrorContext], None]] = None,
):
    """
    Decorator for consistent error handling.

    Args:
        component: Component name for logging
        reraise: Whether to reraise the exception after handling
        log_traceback: Whether to log full traceback
        default_return: Value to return on error if not reraising
        exceptions: Tuple of exception types to catch
        on_error: Optional callback on error

    Usage:
        @handle_errors(component="OMS", reraise=False, default_return=None)
        def process_order(order):
            ...
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> T:
            try:
                return func(*args, **kwargs)
            except exceptions as e:
                # Build context
                context = build_error_context(
                    exception=e,
                    component=component,
                    process_name=func.__name__,
                )

                # Track error
                get_error_tracker().record(context)

                # Log error
                logger = _get_logger_from_args(args, kwargs)
                if logger:
                    error_msg = context.to_log_string()
                    if log_traceback:
                        error_msg += f"\n{context.stack_trace}"
                    logger.error(error_msg)

                # Call error callback
                if on_error:
                    try:
                        on_error(e, context)
                    except Exception:
                        pass  # Don't let callback errors propagate

                if reraise:
                    raise
                return default_return

        return wrapper
    return decorator


def retry_on_error(
    max_retries: int = 3,
    backoff_factor: float = 1.0,
    max_backoff: float = 30.0,
    exceptions: Tuple[Type[Exception], ...] = (Exception,),
    component: str = "",
):
    """
    Decorator for automatic retry with exponential backoff.

    Args:
        max_retries: Maximum number of retry attempts
        backoff_factor: Base backoff time in seconds
        max_backoff: Maximum backoff time
        exceptions: Tuple of exception types to retry on
        component: Component name for logging

    Usage:
        @retry_on_error(max_retries=3, exceptions=(BrokerNetworkException,))
        def call_broker_api():
            ...
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> T:
            last_exception = None
            logger = _get_logger_from_args(args, kwargs)

            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e

                    if attempt < max_retries:
                        # Calculate backoff
                        backoff = min(
                            backoff_factor * (2 ** attempt),
                            max_backoff
                        )

                        if logger:
                            logger.warning(
                                f"[{component}] {func.__name__} failed (attempt {attempt + 1}/{max_retries + 1}): {e}. "
                                f"Retrying in {backoff:.1f}s"
                            )

                        time.sleep(backoff)
                    else:
                        # Build and track error context
                        context = build_error_context(
                            exception=e,
                            component=component,
                            process_name=func.__name__,
                        )
                        context.retry_count = max_retries
                        context.recovery_attempted = True
                        context.recovery_status = "FAILED"
                        get_error_tracker().record(context)

                        if logger:
                            logger.error(
                                f"[{component}] {func.__name__} failed after {max_retries + 1} attempts: {e}"
                            )

            raise last_exception

        return wrapper
    return decorator


def safe_execute(
    func: Callable[..., T],
    *args,
    default: T = None,
    logger=None,
    component: str = "",
    **kwargs
) -> Tuple[bool, T, Optional[Exception]]:
    """
    Safely execute a function and return (success, result, exception).

    Args:
        func: Function to execute
        *args: Positional arguments
        default: Default value on failure
        logger: Logger instance
        component: Component name for logging
        **kwargs: Keyword arguments

    Returns:
        Tuple of (success: bool, result: T, exception: Optional[Exception])

    Usage:
        success, result, error = safe_execute(
            process_order,
            order,
            logger=logger,
            component="OMS"
        )
        if not success:
            logger.error(f"Failed: {error}")
    """
    try:
        result = func(*args, **kwargs)
        return True, result, None
    except Exception as e:
        context = build_error_context(
            exception=e,
            component=component,
            process_name=func.__name__,
        )
        get_error_tracker().record(context)

        if logger:
            logger.error(f"[{component}] {func.__name__} failed: {e}")

        return False, default, e


class ErrorScope:
    """
    Context manager for error isolation and handling.

    Usage:
        with ErrorScope("order_processing", logger) as scope:
            process_order(order)
            if scope.has_error:
                # Handle error
                pass
    """

    def __init__(
        self,
        name: str,
        logger=None,
        component: str = "",
        reraise: bool = False,
        log_traceback: bool = True,
    ):
        self.name = name
        self.logger = logger
        self.component = component
        self.reraise = reraise
        self.log_traceback = log_traceback

        self.has_error = False
        self.exception: Optional[Exception] = None
        self.context: Optional[ErrorContext] = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_val is not None:
            self.has_error = True
            self.exception = exc_val
            self.context = build_error_context(
                exception=exc_val,
                component=self.component,
                process_name=self.name,
            )

            # Track error
            get_error_tracker().record(self.context)

            # Log error
            if self.logger:
                error_msg = f"[{self.component}] {self.name} failed: {exc_val}"
                if self.log_traceback:
                    error_msg += f"\n{traceback.format_exc()}"
                self.logger.error(error_msg)

            # Return True to suppress exception if not reraising
            return not self.reraise

        return False


def log_exception(
    exception: Exception,
    logger,
    component: str = "",
    message: str = "",
    include_traceback: bool = True,
    request_data: Optional[Dict[str, Any]] = None,
):
    """
    Log an exception with full context.

    Args:
        exception: The exception to log
        logger: Logger instance
        component: Component name
        message: Additional message
        include_traceback: Whether to include traceback
        request_data: Optional request data for context
    """
    context = build_error_context(
        exception=exception,
        component=component,
        request_data=request_data,
    )

    # Track error
    get_error_tracker().record(context)

    # Build log message
    parts = []
    if context.error_id:
        parts.append(f"[{context.error_id}]")
    if component:
        parts.append(f"[{component}]")
    if message:
        parts.append(message)
    else:
        parts.append(str(exception))

    log_msg = " ".join(parts)

    if include_traceback:
        log_msg += f"\n{context.stack_trace}"

    logger.error(log_msg)

    return context


def _get_logger_from_args(args: tuple, kwargs: dict):
    """Extract logger from function arguments"""
    # Check kwargs
    if 'logger' in kwargs:
        return kwargs['logger']

    # Check if first arg is self with logger attribute
    if args and hasattr(args[0], 'logger'):
        return args[0].logger

    return None


__all__ = [
    'handle_errors',
    'retry_on_error',
    'safe_execute',
    'ErrorScope',
    'log_exception',
]
