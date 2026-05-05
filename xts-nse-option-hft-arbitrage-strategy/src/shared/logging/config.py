"""
Logging Configuration
=====================
Configuration dataclass and log level enum.
"""

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional


class LogLevel(Enum):
    """Log severity levels"""
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"

    def __ge__(self, other):
        order = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        return order.index(self.value) >= order.index(other.value)

    def __gt__(self, other):
        order = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        return order.index(self.value) > order.index(other.value)


@dataclass
class LogConfig:
    """
    Logger configuration

    Attributes:
        level: Minimum log level
        log_dir: Base directory for logs (default: logs/)
        enable_console: Write to console
        enable_file: Write to file
        use_colors: Use ANSI colors in console
        immediate_flush: Flush after each write (HFT requirement)
    """
    level: LogLevel = LogLevel.INFO
    log_dir: Path = field(default_factory=lambda: Path("logs"))
    enable_console: bool = True
    enable_file: bool = True
    use_colors: bool = True
    immediate_flush: bool = True  # Critical for HFT

    def __post_init__(self):
        if isinstance(self.log_dir, str):
            self.log_dir = Path(self.log_dir)
        if isinstance(self.level, str):
            self.level = LogLevel(self.level)


# Component name normalization mapping
COMPONENT_MAPPING = {
    # OMS related
    "oms": "OMS",
    "omsrunner": "OMS",
    "omsengine": "OMS",
    "orderentry": "OMS",
    "ordermanager": "OMS",
    "orders": "OMS",

    # Market Data related
    "marketdata": "MarketData",
    "marketdatapublisher": "MarketData",
    "marketdataconsumer": "MarketData",
    "publisher": "MarketData",
    "marketdatahandler": "MarketData",

    # Strategy related
    "strategy": "Strategy",
    "arbitrage": "Strategy",
    "arbitragestrategy": "Strategy",
    "entryhandler": "Strategy",
    "entryhandlertest": "Strategy",
    "signals": "Strategy",
    "signal": "Strategy",
    "system": "Strategy",

    # Risk/RMS related
    "risk": "RMS",
    "rms": "RMS",
    "riskmanager": "RMS",
    "positionmanager": "RMS",
    "positions": "RMS",

    # Trading related
    "trading": "Trading",
    "trades": "Trading",
    "trade": "Trading",

    # PnL related
    "pnl": "PnL",
    "p&l": "PnL",

    # Data related
    "data": "Data",
}


def normalize_component(name: str) -> str:
    """
    Normalize component name to group related components.

    Args:
        name: Raw component name

    Returns:
        Normalized component name
    """
    if not name:
        return "System"
    normalized = name.lower().replace(" ", "").replace("_", "")
    return COMPONENT_MAPPING.get(normalized, name)


__all__ = ['LogLevel', 'LogConfig', 'normalize_component', 'COMPONENT_MAPPING']
