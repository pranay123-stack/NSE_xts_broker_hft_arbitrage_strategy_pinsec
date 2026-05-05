"""
Custom Exceptions
=================
Centralized exception hierarchy for XTS HFT System.

Hierarchy:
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
"""

from typing import Optional, Dict, Any
from datetime import datetime

from .error_codes import ErrorCode, get_error_message


class HFTException(Exception):
    """
    Base exception for all XTS HFT System errors.

    Attributes:
        code: Error code from ErrorCode enum
        message: Human-readable error message
        details: Additional error context
        timestamp: When the error occurred
        recoverable: Whether error can be recovered from
        original_exception: The underlying exception if any
    """

    def __init__(
        self,
        code: ErrorCode,
        message: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        recoverable: bool = True,
        original_exception: Optional[Exception] = None
    ):
        self.code = code
        self.message = message or get_error_message(code)
        self.details = details or {}
        self.timestamp = datetime.now()
        self.recoverable = recoverable
        self.original_exception = original_exception

        super().__init__(self.message)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for logging/serialization"""
        return {
            'error_code': self.code.value,
            'error_name': self.code.name,
            'message': self.message,
            'details': self.details,
            'timestamp': self.timestamp.isoformat(),
            'recoverable': self.recoverable,
            'original_error': str(self.original_exception) if self.original_exception else None
        }

    def __str__(self) -> str:
        base = f"[{self.code.name}] {self.message}"
        if self.details:
            base += f" | Details: {self.details}"
        return base

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(code={self.code.name}, message='{self.message}')"


# =============================================================================
# BROKER EXCEPTIONS
# =============================================================================

class BrokerException(HFTException):
    """Base exception for broker/XTS API errors"""

    def __init__(
        self,
        code: ErrorCode = ErrorCode.BROKER_CONNECTION_FAILED,
        message: Optional[str] = None,
        **kwargs
    ):
        super().__init__(code, message, **kwargs)


class BrokerAuthException(BrokerException):
    """Authentication/token errors with broker"""

    def __init__(
        self,
        message: str = "Broker authentication failed",
        token_expired: bool = False,
        **kwargs
    ):
        code = ErrorCode.BROKER_TOKEN_EXPIRED if token_expired else ErrorCode.BROKER_AUTH_FAILED
        details = kwargs.pop('details', {})
        details['token_expired'] = token_expired
        super().__init__(code, message, details=details, **kwargs)


class BrokerOrderException(BrokerException):
    """Order-related broker errors"""

    def __init__(
        self,
        message: str = "Order rejected by broker",
        order_id: Optional[str] = None,
        rejection_reason: Optional[str] = None,
        **kwargs
    ):
        details = kwargs.pop('details', {})
        if order_id:
            details['order_id'] = order_id
        if rejection_reason:
            details['rejection_reason'] = rejection_reason
        super().__init__(ErrorCode.BROKER_ORDER_REJECTED, message, details=details, **kwargs)


class BrokerRateLimitException(BrokerException):
    """Rate limiting errors"""

    def __init__(
        self,
        message: str = "Broker rate limit exceeded",
        retry_after: Optional[float] = None,
        **kwargs
    ):
        details = kwargs.pop('details', {})
        if retry_after:
            details['retry_after_seconds'] = retry_after
        super().__init__(
            ErrorCode.BROKER_RATE_LIMIT_EXCEEDED,
            message,
            details=details,
            recoverable=True,
            **kwargs
        )
        self.retry_after = retry_after


class BrokerNetworkException(BrokerException):
    """Network/connection errors with broker"""

    def __init__(
        self,
        message: str = "Broker connection failed",
        timeout: bool = False,
        **kwargs
    ):
        code = ErrorCode.BROKER_CONNECTION_TIMEOUT if timeout else ErrorCode.BROKER_CONNECTION_FAILED
        super().__init__(code, message, recoverable=True, **kwargs)


# =============================================================================
# REDIS EXCEPTIONS
# =============================================================================

class RedisException(HFTException):
    """Base exception for Redis errors"""

    def __init__(
        self,
        code: ErrorCode = ErrorCode.REDIS_CONNECTION_FAILED,
        message: Optional[str] = None,
        **kwargs
    ):
        super().__init__(code, message, **kwargs)


class RedisConnectionException(RedisException):
    """Redis connection errors"""

    def __init__(
        self,
        message: str = "Failed to connect to Redis",
        host: Optional[str] = None,
        port: Optional[int] = None,
        **kwargs
    ):
        details = kwargs.pop('details', {})
        if host:
            details['host'] = host
        if port:
            details['port'] = port
        super().__init__(
            ErrorCode.REDIS_CONNECTION_FAILED,
            message,
            details=details,
            recoverable=True,
            **kwargs
        )


class RedisStreamException(RedisException):
    """Redis stream operation errors"""

    def __init__(
        self,
        message: str = "Redis stream operation failed",
        stream: Optional[str] = None,
        operation: Optional[str] = None,
        **kwargs
    ):
        details = kwargs.pop('details', {})
        if stream:
            details['stream'] = stream
        if operation:
            details['operation'] = operation
        super().__init__(ErrorCode.REDIS_STREAM_READ_FAILED, message, details=details, **kwargs)


class RedisTimeoutException(RedisException):
    """Redis timeout errors"""

    def __init__(
        self,
        message: str = "Redis operation timed out",
        timeout_seconds: Optional[float] = None,
        **kwargs
    ):
        details = kwargs.pop('details', {})
        if timeout_seconds:
            details['timeout_seconds'] = timeout_seconds
        super().__init__(
            ErrorCode.REDIS_CONNECTION_TIMEOUT,
            message,
            details=details,
            recoverable=True,
            **kwargs
        )


# =============================================================================
# DATABASE EXCEPTIONS
# =============================================================================

class DatabaseException(HFTException):
    """Base exception for database errors"""

    def __init__(
        self,
        code: ErrorCode = ErrorCode.DB_CONNECTION_FAILED,
        message: Optional[str] = None,
        **kwargs
    ):
        super().__init__(code, message, **kwargs)


class DatabaseConnectionException(DatabaseException):
    """Database connection errors"""

    def __init__(
        self,
        message: str = "Failed to connect to database",
        host: Optional[str] = None,
        port: Optional[int] = None,
        **kwargs
    ):
        details = kwargs.pop('details', {})
        if host:
            details['host'] = host
        if port:
            details['port'] = port
        super().__init__(
            ErrorCode.DB_CONNECTION_FAILED,
            message,
            details=details,
            recoverable=True,
            **kwargs
        )


class DatabaseQueryException(DatabaseException):
    """Database query errors"""

    def __init__(
        self,
        message: str = "Database query failed",
        query: Optional[str] = None,
        error: Optional[str] = None,
        **kwargs
    ):
        details = kwargs.pop('details', {})
        if query:
            # Truncate long queries
            details['query'] = query[:200] + '...' if len(query) > 200 else query
        if error:
            details['error'] = error
        super().__init__(ErrorCode.DB_QUERY_FAILED, message, details=details, **kwargs)


class DatabaseIntegrityException(DatabaseException):
    """Database integrity constraint violations"""

    def __init__(
        self,
        message: str = "Database integrity constraint violated",
        constraint: Optional[str] = None,
        **kwargs
    ):
        details = kwargs.pop('details', {})
        if constraint:
            details['constraint'] = constraint
        super().__init__(
            ErrorCode.DB_INTEGRITY_ERROR,
            message,
            details=details,
            recoverable=False,
            **kwargs
        )


# =============================================================================
# VALIDATION EXCEPTIONS
# =============================================================================

class ValidationException(HFTException):
    """Base exception for validation errors"""

    def __init__(
        self,
        code: ErrorCode = ErrorCode.VALIDATION_FAILED,
        message: Optional[str] = None,
        field: Optional[str] = None,
        value: Any = None,
        **kwargs
    ):
        details = kwargs.pop('details', {})
        if field:
            details['field'] = field
        if value is not None:
            details['value'] = str(value)
        super().__init__(code, message, details=details, recoverable=False, **kwargs)


class InvalidInstrumentException(ValidationException):
    """Invalid instrument ID"""

    def __init__(
        self,
        instrument_id: Any,
        message: Optional[str] = None,
        **kwargs
    ):
        msg = message or f"Invalid instrument ID: {instrument_id}"
        super().__init__(
            ErrorCode.VALIDATION_INVALID_INSTRUMENT,
            msg,
            field='instrument_id',
            value=instrument_id,
            **kwargs
        )


class InvalidPriceException(ValidationException):
    """Invalid price value"""

    def __init__(
        self,
        price: Any,
        message: Optional[str] = None,
        reason: Optional[str] = None,
        **kwargs
    ):
        msg = message or f"Invalid price: {price}"
        if reason:
            msg += f" ({reason})"
        super().__init__(
            ErrorCode.VALIDATION_INVALID_PRICE,
            msg,
            field='price',
            value=price,
            **kwargs
        )


class InvalidQuantityException(ValidationException):
    """Invalid quantity value"""

    def __init__(
        self,
        quantity: Any,
        message: Optional[str] = None,
        **kwargs
    ):
        msg = message or f"Invalid quantity: {quantity}"
        super().__init__(
            ErrorCode.VALIDATION_INVALID_QUANTITY,
            msg,
            field='quantity',
            value=quantity,
            **kwargs
        )


class InvalidSignalException(ValidationException):
    """Invalid trading signal"""

    def __init__(
        self,
        signal_id: Optional[str] = None,
        message: Optional[str] = None,
        reason: Optional[str] = None,
        **kwargs
    ):
        msg = message or "Invalid signal"
        details = kwargs.pop('details', {})
        if signal_id:
            details['signal_id'] = signal_id
        if reason:
            details['reason'] = reason
        super().__init__(
            ErrorCode.VALIDATION_INVALID_SIGNAL,
            msg,
            details=details,
            **kwargs
        )


# =============================================================================
# RISK EXCEPTIONS
# =============================================================================

class RiskException(HFTException):
    """Base exception for risk management errors"""

    def __init__(
        self,
        code: ErrorCode = ErrorCode.RISK_CHECK_FAILED,
        message: Optional[str] = None,
        **kwargs
    ):
        super().__init__(code, message, recoverable=False, **kwargs)


class PositionLimitException(RiskException):
    """Position limit exceeded"""

    def __init__(
        self,
        current_position: int,
        limit: int,
        message: Optional[str] = None,
        **kwargs
    ):
        msg = message or f"Position limit exceeded: {current_position}/{limit}"
        details = kwargs.pop('details', {})
        details['current_position'] = current_position
        details['limit'] = limit
        super().__init__(
            ErrorCode.RISK_POSITION_LIMIT_EXCEEDED,
            msg,
            details=details,
            **kwargs
        )


class DailyLossLimitException(RiskException):
    """Daily loss limit exceeded"""

    def __init__(
        self,
        current_loss: float,
        limit: float,
        message: Optional[str] = None,
        **kwargs
    ):
        msg = message or f"Daily loss limit exceeded: {current_loss}/{limit}"
        details = kwargs.pop('details', {})
        details['current_loss'] = current_loss
        details['limit'] = limit
        super().__init__(
            ErrorCode.RISK_DAILY_LOSS_LIMIT_EXCEEDED,
            msg,
            details=details,
            **kwargs
        )


class InsufficientMarginException(RiskException):
    """Insufficient margin for order"""

    def __init__(
        self,
        required: float,
        available: float,
        message: Optional[str] = None,
        **kwargs
    ):
        msg = message or f"Insufficient margin: required={required}, available={available}"
        details = kwargs.pop('details', {})
        details['required_margin'] = required
        details['available_margin'] = available
        super().__init__(
            ErrorCode.RISK_MARGIN_INSUFFICIENT,
            msg,
            details=details,
            **kwargs
        )


# =============================================================================
# CONFIGURATION EXCEPTIONS
# =============================================================================

class ConfigException(HFTException):
    """Base exception for configuration errors"""

    def __init__(
        self,
        code: ErrorCode = ErrorCode.CONFIG_INVALID,
        message: Optional[str] = None,
        **kwargs
    ):
        super().__init__(code, message, recoverable=False, **kwargs)


class ConfigNotFoundException(ConfigException):
    """Configuration file not found"""

    def __init__(
        self,
        config_path: str,
        message: Optional[str] = None,
        **kwargs
    ):
        msg = message or f"Configuration file not found: {config_path}"
        details = kwargs.pop('details', {})
        details['config_path'] = config_path
        super().__init__(ErrorCode.CONFIG_NOT_FOUND, msg, details=details, **kwargs)


class ConfigInvalidException(ConfigException):
    """Invalid configuration value"""

    def __init__(
        self,
        key: str,
        value: Any = None,
        message: Optional[str] = None,
        **kwargs
    ):
        msg = message or f"Invalid configuration: {key}"
        details = kwargs.pop('details', {})
        details['key'] = key
        if value is not None:
            details['value'] = str(value)
        super().__init__(ErrorCode.CONFIG_INVALID, msg, details=details, **kwargs)


# =============================================================================
# SYSTEM EXCEPTIONS
# =============================================================================

class SystemException(HFTException):
    """Base exception for system/infrastructure errors"""

    def __init__(
        self,
        code: ErrorCode = ErrorCode.SYSTEM_STARTUP_FAILED,
        message: Optional[str] = None,
        **kwargs
    ):
        super().__init__(code, message, **kwargs)


class StartupException(SystemException):
    """System startup failure"""

    def __init__(
        self,
        component: str,
        message: Optional[str] = None,
        **kwargs
    ):
        msg = message or f"Failed to start: {component}"
        details = kwargs.pop('details', {})
        details['component'] = component
        super().__init__(
            ErrorCode.SYSTEM_STARTUP_FAILED,
            msg,
            details=details,
            recoverable=False,
            **kwargs
        )


class ShutdownException(SystemException):
    """System shutdown failure"""

    def __init__(
        self,
        component: str,
        message: Optional[str] = None,
        **kwargs
    ):
        msg = message or f"Failed to shutdown: {component}"
        details = kwargs.pop('details', {})
        details['component'] = component
        super().__init__(
            ErrorCode.SYSTEM_SHUTDOWN_FAILED,
            msg,
            details=details,
            **kwargs
        )


class HealthCheckException(SystemException):
    """Health check failure"""

    def __init__(
        self,
        service: str,
        message: Optional[str] = None,
        **kwargs
    ):
        msg = message or f"Health check failed: {service}"
        details = kwargs.pop('details', {})
        details['service'] = service
        super().__init__(
            ErrorCode.SYSTEM_HEALTH_CHECK_FAILED,
            msg,
            details=details,
            **kwargs
        )


__all__ = [
    # Base
    'HFTException',

    # Broker
    'BrokerException',
    'BrokerAuthException',
    'BrokerOrderException',
    'BrokerRateLimitException',
    'BrokerNetworkException',

    # Redis
    'RedisException',
    'RedisConnectionException',
    'RedisStreamException',
    'RedisTimeoutException',

    # Database
    'DatabaseException',
    'DatabaseConnectionException',
    'DatabaseQueryException',
    'DatabaseIntegrityException',

    # Validation
    'ValidationException',
    'InvalidInstrumentException',
    'InvalidPriceException',
    'InvalidQuantityException',
    'InvalidSignalException',

    # Risk
    'RiskException',
    'PositionLimitException',
    'DailyLossLimitException',
    'InsufficientMarginException',

    # Config
    'ConfigException',
    'ConfigNotFoundException',
    'ConfigInvalidException',

    # System
    'SystemException',
    'StartupException',
    'ShutdownException',
    'HealthCheckException',
]
