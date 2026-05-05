"""
Error Codes
===========
Centralized error code definitions for XTS HFT System.

Code Ranges:
    1000-1999: Broker/XTS API errors
    2000-2999: Redis errors
    3000-3999: Database errors
    4000-4999: Validation errors
    5000-5999: Business logic errors
    6000-6999: Configuration errors
    7000-7999: System/Infrastructure errors
    8000-8999: Network errors
"""

from enum import IntEnum


class ErrorCode(IntEnum):
    """Error codes for XTS HFT System"""

    # =========================================================================
    # SUCCESS (0)
    # =========================================================================
    SUCCESS = 0

    # =========================================================================
    # BROKER/XTS API ERRORS (1000-1999)
    # =========================================================================

    # Authentication (1000-1099)
    BROKER_AUTH_FAILED = 1001
    BROKER_TOKEN_EXPIRED = 1002
    BROKER_TOKEN_INVALID = 1003
    BROKER_PERMISSION_DENIED = 1004
    BROKER_SESSION_EXPIRED = 1005

    # Order Errors (1100-1199)
    BROKER_ORDER_REJECTED = 1101
    BROKER_ORDER_NOT_FOUND = 1102
    BROKER_ORDER_ALREADY_FILLED = 1103
    BROKER_ORDER_ALREADY_CANCELLED = 1104
    BROKER_ORDER_MODIFICATION_FAILED = 1105
    BROKER_ORDER_CANCELLATION_FAILED = 1106
    BROKER_INSUFFICIENT_MARGIN = 1107
    BROKER_INVALID_QUANTITY = 1108
    BROKER_INVALID_PRICE = 1109
    BROKER_INSTRUMENT_NOT_FOUND = 1110

    # Rate Limiting (1200-1299)
    BROKER_RATE_LIMIT_EXCEEDED = 1201
    BROKER_THROTTLED = 1202
    BROKER_TOO_MANY_REQUESTS = 1203

    # Network/Connection (1300-1399)
    BROKER_CONNECTION_FAILED = 1301
    BROKER_CONNECTION_TIMEOUT = 1302
    BROKER_CONNECTION_RESET = 1303
    BROKER_WEBSOCKET_DISCONNECTED = 1304
    BROKER_API_UNAVAILABLE = 1305

    # Data Errors (1400-1499)
    BROKER_INVALID_RESPONSE = 1401
    BROKER_DATA_PARSE_ERROR = 1402
    BROKER_EMPTY_RESPONSE = 1403

    # =========================================================================
    # REDIS ERRORS (2000-2999)
    # =========================================================================

    # Connection (2000-2099)
    REDIS_CONNECTION_FAILED = 2001
    REDIS_CONNECTION_TIMEOUT = 2002
    REDIS_CONNECTION_RESET = 2003
    REDIS_AUTH_FAILED = 2004
    REDIS_POOL_EXHAUSTED = 2005

    # Stream Operations (2100-2199)
    REDIS_STREAM_CREATE_FAILED = 2101
    REDIS_STREAM_READ_FAILED = 2102
    REDIS_STREAM_WRITE_FAILED = 2103
    REDIS_STREAM_GROUP_EXISTS = 2104
    REDIS_STREAM_ACK_FAILED = 2105
    REDIS_STREAM_CLAIM_FAILED = 2106
    REDIS_STREAM_PENDING_ERROR = 2107

    # Pub/Sub (2200-2299)
    REDIS_PUBLISH_FAILED = 2201
    REDIS_SUBSCRIBE_FAILED = 2202
    REDIS_UNSUBSCRIBE_FAILED = 2203

    # Cache/State (2300-2399)
    REDIS_GET_FAILED = 2301
    REDIS_SET_FAILED = 2302
    REDIS_DELETE_FAILED = 2303
    REDIS_KEY_NOT_FOUND = 2304
    REDIS_SERIALIZATION_ERROR = 2305

    # =========================================================================
    # DATABASE ERRORS (3000-3999)
    # =========================================================================

    # Connection (3000-3099)
    DB_CONNECTION_FAILED = 3001
    DB_CONNECTION_TIMEOUT = 3002
    DB_CONNECTION_RESET = 3003
    DB_POOL_EXHAUSTED = 3004
    DB_AUTH_FAILED = 3005

    # Query Errors (3100-3199)
    DB_QUERY_FAILED = 3101
    DB_QUERY_TIMEOUT = 3102
    DB_SYNTAX_ERROR = 3103
    DB_DEADLOCK = 3104

    # Data Integrity (3200-3299)
    DB_INTEGRITY_ERROR = 3201
    DB_DUPLICATE_KEY = 3202
    DB_FOREIGN_KEY_VIOLATION = 3203
    DB_CHECK_CONSTRAINT_VIOLATION = 3204
    DB_NOT_NULL_VIOLATION = 3205

    # Transaction (3300-3399)
    DB_TRANSACTION_FAILED = 3301
    DB_ROLLBACK_FAILED = 3302
    DB_COMMIT_FAILED = 3303

    # =========================================================================
    # VALIDATION ERRORS (4000-4999)
    # =========================================================================

    # Input Validation (4000-4099)
    VALIDATION_FAILED = 4001
    VALIDATION_REQUIRED_FIELD_MISSING = 4002
    VALIDATION_INVALID_TYPE = 4003
    VALIDATION_OUT_OF_RANGE = 4004
    VALIDATION_INVALID_FORMAT = 4005

    # Instrument Validation (4100-4199)
    VALIDATION_INVALID_INSTRUMENT = 4101
    VALIDATION_INSTRUMENT_NOT_TRADEABLE = 4102
    VALIDATION_INSTRUMENT_EXPIRED = 4103

    # Price Validation (4200-4299)
    VALIDATION_INVALID_PRICE = 4201
    VALIDATION_PRICE_NEGATIVE = 4202
    VALIDATION_PRICE_ZERO = 4203
    VALIDATION_PRICE_STALE = 4204
    VALIDATION_SPREAD_INVALID = 4205

    # Quantity Validation (4300-4399)
    VALIDATION_INVALID_QUANTITY = 4301
    VALIDATION_QUANTITY_NEGATIVE = 4302
    VALIDATION_QUANTITY_ZERO = 4303
    VALIDATION_LOT_SIZE_INVALID = 4304

    # Signal Validation (4400-4499)
    VALIDATION_INVALID_SIGNAL = 4401
    VALIDATION_SIGNAL_STALE = 4402
    VALIDATION_SIGNAL_DUPLICATE = 4403

    # =========================================================================
    # BUSINESS LOGIC ERRORS (5000-5999)
    # =========================================================================

    # Risk Management (5000-5099)
    RISK_CHECK_FAILED = 5001
    RISK_POSITION_LIMIT_EXCEEDED = 5002
    RISK_DAILY_LOSS_LIMIT_EXCEEDED = 5003
    RISK_ORDER_VALUE_EXCEEDED = 5004
    RISK_EXPOSURE_LIMIT_EXCEEDED = 5005
    RISK_MARGIN_INSUFFICIENT = 5006

    # Position Management (5100-5199)
    POSITION_NOT_FOUND = 5101
    POSITION_ALREADY_CLOSED = 5102
    POSITION_ALREADY_EXISTS = 5103
    POSITION_UPDATE_FAILED = 5104

    # Order Management (5200-5299)
    ORDER_NOT_FOUND = 5201
    ORDER_ALREADY_PROCESSED = 5202
    ORDER_STATE_INVALID = 5203
    ORDER_MULTI_LEG_INCOMPLETE = 5204

    # Strategy (5300-5399)
    STRATEGY_ENTRY_CONDITION_NOT_MET = 5301
    STRATEGY_EXIT_CONDITION_NOT_MET = 5302
    STRATEGY_ARBITRAGE_EXPIRED = 5303
    STRATEGY_NO_OPPORTUNITY = 5304

    # =========================================================================
    # CONFIGURATION ERRORS (6000-6999)
    # =========================================================================
    CONFIG_NOT_FOUND = 6001
    CONFIG_INVALID = 6002
    CONFIG_PARSE_ERROR = 6003
    CONFIG_MISSING_KEY = 6004
    CONFIG_INVALID_VALUE = 6005
    CONFIG_VALIDATION_FAILED = 6006
    CONFIG_RELOAD_FAILED = 6007

    # =========================================================================
    # SYSTEM/INFRASTRUCTURE ERRORS (7000-7999)
    # =========================================================================

    # Process Errors (7000-7099)
    SYSTEM_STARTUP_FAILED = 7001
    SYSTEM_SHUTDOWN_FAILED = 7002
    SYSTEM_HEALTH_CHECK_FAILED = 7003
    SYSTEM_DEPENDENCY_UNAVAILABLE = 7004

    # Resource Errors (7100-7199)
    SYSTEM_OUT_OF_MEMORY = 7101
    SYSTEM_DISK_FULL = 7102
    SYSTEM_CPU_OVERLOAD = 7103
    SYSTEM_THREAD_POOL_EXHAUSTED = 7104

    # Recovery Errors (7200-7299)
    RECOVERY_FAILED = 7201
    RECOVERY_DATA_CORRUPTED = 7202
    RECOVERY_TIMEOUT = 7203

    # =========================================================================
    # NETWORK ERRORS (8000-8999)
    # =========================================================================
    NETWORK_UNREACHABLE = 8001
    NETWORK_TIMEOUT = 8002
    NETWORK_DNS_FAILED = 8003
    NETWORK_SSL_ERROR = 8004
    NETWORK_CONNECTION_REFUSED = 8005


# Error code to message mapping
ERROR_MESSAGES = {
    ErrorCode.SUCCESS: "Success",

    # Broker errors
    ErrorCode.BROKER_AUTH_FAILED: "Broker authentication failed",
    ErrorCode.BROKER_TOKEN_EXPIRED: "Broker token has expired",
    ErrorCode.BROKER_ORDER_REJECTED: "Order rejected by broker",
    ErrorCode.BROKER_RATE_LIMIT_EXCEEDED: "Broker rate limit exceeded",
    ErrorCode.BROKER_CONNECTION_FAILED: "Failed to connect to broker",
    ErrorCode.BROKER_CONNECTION_TIMEOUT: "Broker connection timed out",

    # Redis errors
    ErrorCode.REDIS_CONNECTION_FAILED: "Failed to connect to Redis",
    ErrorCode.REDIS_STREAM_READ_FAILED: "Failed to read from Redis stream",
    ErrorCode.REDIS_STREAM_WRITE_FAILED: "Failed to write to Redis stream",

    # Database errors
    ErrorCode.DB_CONNECTION_FAILED: "Failed to connect to database",
    ErrorCode.DB_QUERY_TIMEOUT: "Database query timed out",
    ErrorCode.DB_INTEGRITY_ERROR: "Database integrity constraint violated",

    # Validation errors
    ErrorCode.VALIDATION_FAILED: "Validation failed",
    ErrorCode.VALIDATION_INVALID_PRICE: "Invalid price",
    ErrorCode.VALIDATION_INVALID_QUANTITY: "Invalid quantity",

    # Risk errors
    ErrorCode.RISK_CHECK_FAILED: "Risk check failed",
    ErrorCode.RISK_POSITION_LIMIT_EXCEEDED: "Position limit exceeded",
    ErrorCode.RISK_DAILY_LOSS_LIMIT_EXCEEDED: "Daily loss limit exceeded",

    # Config errors
    ErrorCode.CONFIG_NOT_FOUND: "Configuration file not found",
    ErrorCode.CONFIG_INVALID: "Invalid configuration",

    # System errors
    ErrorCode.SYSTEM_STARTUP_FAILED: "System startup failed",
    ErrorCode.SYSTEM_HEALTH_CHECK_FAILED: "Health check failed",
}


def get_error_message(code: ErrorCode) -> str:
    """Get human-readable message for error code"""
    return ERROR_MESSAGES.get(code, f"Unknown error (code: {code})")


__all__ = ['ErrorCode', 'ERROR_MESSAGES', 'get_error_message']
