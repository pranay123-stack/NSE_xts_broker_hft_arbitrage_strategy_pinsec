"""
================================================================================
CONSTANTS - Centralized constants for the trading system
================================================================================
Single source of truth for all system-wide constants.

Usage:
    from src.constants import RedisChannels, Timeouts, Defaults
================================================================================
"""


class RedisChannels:
    """Redis channel/stream names"""
    # Market Data
    TICKS = "ticks_stream"
    ORDERBOOK = "orderbook_stream"

    # Strategy → OMS
    SIGNALS = "signals_stream"

    # OMS → Strategy/Position
    FILLS = "fills_stream"
    ORDERS = "orders_stream"
    ACKNOWLEDGMENTS = "acks_stream"

    # Position updates
    POSITIONS = "positions_stream"

    # Risk alerts
    RISK_ALERTS = "risk_alerts_stream"

    # Monitoring
    METRICS = "metrics_stream"
    HEARTBEAT = "heartbeat_stream"


class RedisKeys:
    """Redis key prefixes"""
    STATE_PREFIX = "state:"
    POSITION_PREFIX = "position:"
    ORDER_PREFIX = "order:"
    FILL_PREFIX = "fill:"
    CONFIG_PREFIX = "config:"
    LOCK_PREFIX = "lock:"


class Timeouts:
    """Timeout values in milliseconds"""
    ORDER_PLACEMENT = 5000      # 5 seconds
    ORDER_CANCEL = 3000         # 3 seconds
    API_CALL = 10000            # 10 seconds
    REDIS_READ = 1000           # 1 second
    REDIS_WRITE = 1000          # 1 second
    TICK_PROCESSING = 100       # 100 ms
    SIGNAL_PROCESSING = 500     # 500 ms
    EXECUTION_TOTAL = 30000     # 30 seconds


class Defaults:
    """Default values"""
    LOT_SIZE = 75               # NIFTY lot size
    QUANTITY_PER_LOT = 75
    MAX_LOTS = 50
    MIN_SPREAD = 5.0
    MAX_SPREAD = 50.0
    SLIPPAGE_PCT = 0.5


class InstrumentTypes:
    """Instrument type identifiers"""
    OPTIDX = "OPTIDX"           # Index options
    FUTIDX = "FUTIDX"           # Index futures
    OPTSTK = "OPTSTK"           # Stock options
    FUTSTK = "FUTSTK"           # Stock futures


class ExchangeSegments:
    """Exchange segment codes"""
    NSE_FO = "NSEFO"            # NSE F&O
    NSE_CM = "NSECM"            # NSE Cash
    BSE_FO = "BSEFO"            # BSE F&O
    BSE_CM = "BSECM"            # BSE Cash


__all__ = [
    'RedisChannels',
    'RedisKeys',
    'Timeouts',
    'Defaults',
    'InstrumentTypes',
    'ExchangeSegments'
]
