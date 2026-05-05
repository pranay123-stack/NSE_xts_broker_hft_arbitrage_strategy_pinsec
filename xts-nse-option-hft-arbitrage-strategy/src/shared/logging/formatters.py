"""
Log Formatters
==============
Text, JSON, and Colored output formatters.
"""

import json
from datetime import datetime
from typing import Optional


class Colors:
    """ANSI color codes for terminal output"""
    RESET = '\033[0m'
    RED = '\033[91m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    MAGENTA = '\033[95m'
    CYAN = '\033[96m'
    WHITE = '\033[97m'
    BOLD = '\033[1m'


class TextFormatter:
    """
    Plain text formatter for file output.

    Format: [timestamp][component][level][redis_flow] message
    """

    @staticmethod
    def format(
        timestamp: datetime,
        component: str,
        level: str,
        message: str,
        redis_flow: Optional[str] = None
    ) -> str:
        ts = timestamp.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        flow = f"[{redis_flow}]" if redis_flow else ""
        return f"[{ts}][{component}][{level}]{flow} {message}"


class ColoredFormatter:
    """
    Colored text formatter for console output.

    Same format as TextFormatter but with ANSI colors.
    """

    LEVEL_COLORS = {
        "DEBUG": Colors.WHITE,
        "INFO": Colors.BLUE,
        "WARNING": Colors.YELLOW,
        "ERROR": Colors.RED,
        "CRITICAL": Colors.RED + Colors.BOLD,
    }

    @staticmethod
    def format(
        timestamp: datetime,
        component: str,
        level: str,
        message: str,
        redis_flow: Optional[str] = None
    ) -> str:
        ts = timestamp.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        flow = f"[{redis_flow}]" if redis_flow else ""

        # Determine color
        if level in ("ERROR", "CRITICAL"):
            color = Colors.RED
        elif level == "WARNING":
            color = Colors.YELLOW
        elif redis_flow and "→" in redis_flow:
            # Check if sending (component→channel) or receiving (channel→component)
            parts = redis_flow.split("→")
            if len(parts) == 2 and parts[0] == component:
                color = Colors.GREEN  # Sending
            else:
                color = Colors.CYAN  # Receiving
        else:
            color = Colors.BLUE

        return f"{color}[{ts}][{component}][{level}]{flow}{Colors.RESET} {message}"


class JSONFormatter:
    """
    JSON formatter for structured logging.

    Output: {"timestamp": "...", "component": "...", "level": "...", "message": "..."}
    """

    @staticmethod
    def format(
        timestamp: datetime,
        component: str,
        level: str,
        message: str,
        redis_flow: Optional[str] = None,
        **extra
    ) -> str:
        data = {
            "timestamp": timestamp.isoformat(),
            "component": component,
            "level": level,
            "message": message,
        }
        if redis_flow:
            data["redis_flow"] = redis_flow
        if extra:
            data.update(extra)
        return json.dumps(data)


__all__ = ['Colors', 'TextFormatter', 'ColoredFormatter', 'JSONFormatter']
