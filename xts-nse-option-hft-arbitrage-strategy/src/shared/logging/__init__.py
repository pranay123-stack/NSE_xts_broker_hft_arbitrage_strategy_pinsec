"""
================================================================================
LOGGING MODULE - XTS HFT SYSTEM
================================================================================

Thread-safe, HFT-optimized logging with colored console and daily file rotation.

STRUCTURE:
    logging/
    ├── __init__.py      # Main exports + get_logger factory
    ├── config.py        # LogLevel, LogConfig, component normalization
    ├── formatters.py    # Text, Colored, JSON formatters
    ├── handlers.py      # Console and File handlers
    ├── base.py          # BaseLogger abstract class
    └── logger.py        # HFTLogger (extends BaseLogger)

USAGE:
    from src.shared.logging import get_logger

    # Get logger for your component
    logger = get_logger("OMS")

    # Basic logging
    logger.info("Order management system started")
    logger.warning("High latency detected")
    logger.error("Order placement failed")
    logger.debug("Processing order")

    # Redis flow logging (colored arrows)
    logger.redis_send("stream:orders", {"order_id": "123", "action": "BUY"})
    logger.redis_receive("stream:fills", {"fill_id": "456", "status": "FILLED"})

OUTPUT FORMAT:
    Console (colored): [2025-12-04 10:30:45.123][OMS][INFO] Message
    File (plain):      [2025-12-04 10:30:45.123][OMS][INFO] Message

    Redis send (green):  [2025-12-04 10:30:45.123][OMS][INFO][OMS→stream:orders] {"order_id": "123"}
    Redis recv (cyan):   [2025-12-04 10:30:45.123][OMS][INFO][stream:fills→OMS] {"fill_id": "456"}

LOG FILES:
    logs/
    └── 2025-12-04/
        ├── oms.log
        ├── marketdata.log
        ├── strategy.log
        └── rms.log

COMPONENT NORMALIZATION:
    - "OMS", "omsrunner", "OrderManager" → OMS
    - "marketdata", "publisher" → MarketData
    - "strategy", "arbitrage", "signals" → Strategy
    - "risk", "rms", "positions" → RMS

CONFIGURATION:
    from src.shared.logging import get_logger, LogConfig, LogLevel

    # Custom config
    config = LogConfig(
        level=LogLevel.DEBUG,
        log_dir=Path("/var/log/xts"),
        enable_console=True,
        enable_file=True,
        use_colors=True,
        immediate_flush=True
    )
    logger = get_logger("OMS", config=config)

================================================================================
"""

__version__ = "3.0.0"

from pathlib import Path
from typing import Optional, Dict

from .config import LogLevel, LogConfig, normalize_component, COMPONENT_MAPPING
from .formatters import Colors, TextFormatter, ColoredFormatter, JSONFormatter
from .handlers import ConsoleHandler, FileHandler
from .base import BaseLogger
from .logger import HFTLogger


# =============================================================================
# SINGLETON FACTORY
# =============================================================================

_loggers: Dict[str, HFTLogger] = {}
_default_config: Optional[LogConfig] = None


def configure(
    level: LogLevel = LogLevel.INFO,
    log_dir: str = "logs",
    enable_console: bool = True,
    enable_file: bool = True,
    use_colors: bool = True,
    immediate_flush: bool = True
):
    """
    Configure default logger settings.

    Call this once at application startup to set global defaults.
    Must be called BEFORE any get_logger() calls.

    Args:
        level: Minimum log level
        log_dir: Base directory for log files
        enable_console: Enable console output
        enable_file: Enable file output
        use_colors: Enable colored console output
        immediate_flush: Flush after each write (HFT requirement)
    """
    global _default_config
    _default_config = LogConfig(
        level=level,
        log_dir=Path(log_dir),
        enable_console=enable_console,
        enable_file=enable_file,
        use_colors=use_colors,
        immediate_flush=immediate_flush
    )


def get_logger(
    component: str,
    config: Optional[LogConfig] = None,
    log_file: Optional[str] = None,  # Ignored, for backward compatibility
    name: Optional[str] = None  # Alias for component, backward compatibility
) -> HFTLogger:
    """
    Get or create logger for component.

    Returns singleton per normalized component name.

    Args:
        component: Component name (auto-normalized)
        config: Optional custom config (uses default if None)
        log_file: Ignored (for backward compatibility)
        name: Alias for component (for backward compatibility)

    Returns:
        HFTLogger instance

    Example:
        logger = get_logger("OMS")
        logger.info("System started")
    """
    # Support old parameter name
    comp = name if name else component

    # Normalize component name
    normalized = normalize_component(comp)

    # Check cache
    if normalized in _loggers:
        return _loggers[normalized]

    # Create new logger
    cfg = config or _default_config or LogConfig()
    logger = HFTLogger(normalized, cfg)

    # Cache and return
    _loggers[normalized] = logger
    return logger


def close_all():
    """Close all logger instances"""
    for logger in _loggers.values():
        logger.close()
    _loggers.clear()


# =============================================================================
# PUBLIC API
# =============================================================================

__all__ = [
    # Factory
    'get_logger',
    'configure',
    'close_all',

    # Loggers
    'BaseLogger',
    'HFTLogger',

    # Configuration
    'LogLevel',
    'LogConfig',
    'normalize_component',
    'COMPONENT_MAPPING',

    # Formatters
    'Colors',
    'TextFormatter',
    'ColoredFormatter',
    'JSONFormatter',

    # Handlers
    'ConsoleHandler',
    'FileHandler',
]
