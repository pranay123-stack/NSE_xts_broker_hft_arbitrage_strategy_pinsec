"""
================================================================================
ERROR MANAGEMENT MODULE - XTS HFT SYSTEM
================================================================================

Centralized error handling, tracking, and recovery for the HFT system.

STRUCTURE:
    error_management/
    ├── __init__.py          # Main exports
    ├── error_codes.py       # Error code constants
    ├── exceptions.py        # Custom exception hierarchy
    ├── error_context.py     # Error context & tracking
    ├── error_handlers.py    # Handler decorators
    └── error_recovery.py    # Recovery strategies

USAGE:

1. Raising Exceptions:
    from src.shared.error_management import (
        BrokerOrderException,
        ValidationException,
        InvalidPriceException,
    )

    # Raise with context
    raise BrokerOrderException(
        message="Order rejected",
        order_id="ORD-123",
        rejection_reason="Insufficient margin"
    )

    # Validation error
    raise InvalidPriceException(price=-100, reason="Price cannot be negative")

2. Error Handler Decorator:
    from src.shared.error_management import handle_errors, retry_on_error

    @handle_errors(component="OMS", reraise=False, default_return=None)
    def process_order(order):
        # If this throws, error is logged and None is returned
        ...

    @retry_on_error(max_retries=3, exceptions=(BrokerNetworkException,))
    def call_broker_api():
        # Automatically retries with backoff on network errors
        ...

3. Safe Execution:
    from src.shared.error_management import safe_execute

    success, result, error = safe_execute(
        process_order,
        order,
        logger=logger,
        component="OMS"
    )
    if not success:
        logger.error(f"Failed: {error}")

4. Error Scope Context Manager:
    from src.shared.error_management import ErrorScope

    with ErrorScope("order_processing", logger, component="OMS") as scope:
        process_order(order)

    if scope.has_error:
        # Error was logged, handle aftermath
        send_alert(scope.exception)

5. Recovery Management:
    from src.shared.error_management import RecoveryManager

    recovery = RecoveryManager(logger=logger, component="OMS")

    try:
        call_broker()
    except BrokerException as e:
        result = recovery.handle(e)
        if result.should_retry:
            time.sleep(result.retry_after)
            # Retry...

6. Logging Exceptions:
    from src.shared.error_management import log_exception

    try:
        process_order(order)
    except Exception as e:
        log_exception(
            e,
            logger=logger,
            component="OMS",
            message="Order processing failed",
            request_data={'order_id': order.id}
        )

7. Error Tracking:
    from src.shared.error_management import get_error_tracker

    tracker = get_error_tracker()
    stats = tracker.get_stats()
    # {'total_errors': 5, 'error_rate_per_min': 0.5, ...}

EXCEPTION HIERARCHY:
    HFTException (base)
    ├── BrokerException
    │   ├── BrokerAuthException
    │   ├── BrokerOrderException
    │   ├── BrokerRateLimitException
    │   └── BrokerNetworkException
    ├── RedisException
    │   ├── RedisConnectionException
    │   ├── RedisStreamException
    │   └── RedisTimeoutException
    ├── DatabaseException
    │   ├── DatabaseConnectionException
    │   ├── DatabaseQueryException
    │   └── DatabaseIntegrityException
    ├── ValidationException
    │   ├── InvalidInstrumentException
    │   ├── InvalidPriceException
    │   ├── InvalidQuantityException
    │   └── InvalidSignalException
    ├── RiskException
    │   ├── PositionLimitException
    │   ├── DailyLossLimitException
    │   └── InsufficientMarginException
    ├── ConfigException
    │   ├── ConfigNotFoundException
    │   └── ConfigInvalidException
    └── SystemException
        ├── StartupException
        ├── ShutdownException
        └── HealthCheckException

================================================================================
"""

__version__ = "1.0.0"

# =============================================================================
# ERROR CODES
# =============================================================================

from .error_codes import (
    ErrorCode,
    ERROR_MESSAGES,
    get_error_message,
)

# =============================================================================
# EXCEPTIONS
# =============================================================================

from .exceptions import (
    # Base
    HFTException,

    # Broker
    BrokerException,
    BrokerAuthException,
    BrokerOrderException,
    BrokerRateLimitException,
    BrokerNetworkException,

    # Redis
    RedisException,
    RedisConnectionException,
    RedisStreamException,
    RedisTimeoutException,

    # Database
    DatabaseException,
    DatabaseConnectionException,
    DatabaseQueryException,
    DatabaseIntegrityException,

    # Validation
    ValidationException,
    InvalidInstrumentException,
    InvalidPriceException,
    InvalidQuantityException,
    InvalidSignalException,

    # Risk
    RiskException,
    PositionLimitException,
    DailyLossLimitException,
    InsufficientMarginException,

    # Config
    ConfigException,
    ConfigNotFoundException,
    ConfigInvalidException,

    # System
    SystemException,
    StartupException,
    ShutdownException,
    HealthCheckException,
)

# =============================================================================
# ERROR CONTEXT & TRACKING
# =============================================================================

from .error_context import (
    ErrorContext,
    ErrorTracker,
    get_correlation_id,
    set_correlation_id,
    generate_correlation_id,
    correlation_scope,
    build_error_context,
    get_error_tracker,
)

# =============================================================================
# ERROR HANDLERS
# =============================================================================

from .error_handlers import (
    handle_errors,
    retry_on_error,
    safe_execute,
    ErrorScope,
    log_exception,
)

# =============================================================================
# ERROR RECOVERY
# =============================================================================

from .error_recovery import (
    RecoveryAction,
    RecoveryStrategy,
    RecoveryManager,
    RecoveryResult,
    DEFAULT_STRATEGIES,
    with_recovery,
)

# =============================================================================
# PUBLIC API
# =============================================================================

__all__ = [
    # Error Codes
    'ErrorCode',
    'ERROR_MESSAGES',
    'get_error_message',

    # Base Exception
    'HFTException',

    # Broker Exceptions
    'BrokerException',
    'BrokerAuthException',
    'BrokerOrderException',
    'BrokerRateLimitException',
    'BrokerNetworkException',

    # Redis Exceptions
    'RedisException',
    'RedisConnectionException',
    'RedisStreamException',
    'RedisTimeoutException',

    # Database Exceptions
    'DatabaseException',
    'DatabaseConnectionException',
    'DatabaseQueryException',
    'DatabaseIntegrityException',

    # Validation Exceptions
    'ValidationException',
    'InvalidInstrumentException',
    'InvalidPriceException',
    'InvalidQuantityException',
    'InvalidSignalException',

    # Risk Exceptions
    'RiskException',
    'PositionLimitException',
    'DailyLossLimitException',
    'InsufficientMarginException',

    # Config Exceptions
    'ConfigException',
    'ConfigNotFoundException',
    'ConfigInvalidException',

    # System Exceptions
    'SystemException',
    'StartupException',
    'ShutdownException',
    'HealthCheckException',

    # Error Context
    'ErrorContext',
    'ErrorTracker',
    'get_correlation_id',
    'set_correlation_id',
    'generate_correlation_id',
    'correlation_scope',
    'build_error_context',
    'get_error_tracker',

    # Error Handlers
    'handle_errors',
    'retry_on_error',
    'safe_execute',
    'ErrorScope',
    'log_exception',

    # Recovery
    'RecoveryAction',
    'RecoveryStrategy',
    'RecoveryManager',
    'RecoveryResult',
    'DEFAULT_STRATEGIES',
    'with_recovery',
]
