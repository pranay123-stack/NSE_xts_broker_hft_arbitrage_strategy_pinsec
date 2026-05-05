"""
Log Handlers
============
Console and file output handlers.
"""

import sys
from datetime import datetime
from pathlib import Path
from typing import TextIO, Optional

from .formatters import TextFormatter, ColoredFormatter


class ConsoleHandler:
    """
    Console output handler with colored output.

    Writes formatted log messages to stdout/stderr.
    """

    def __init__(self, use_colors: bool = True):
        self.use_colors = use_colors
        self._stdout = sys.stdout
        self._stderr = sys.stderr

    def write(
        self,
        timestamp: datetime,
        component: str,
        level: str,
        message: str,
        redis_flow: Optional[str] = None
    ):
        """Write log entry to console"""
        if self.use_colors:
            formatted = ColoredFormatter.format(
                timestamp, component, level, message, redis_flow
            )
        else:
            formatted = TextFormatter.format(
                timestamp, component, level, message, redis_flow
            )

        # Use stderr for errors, stdout for everything else
        stream = self._stderr if level in ("ERROR", "CRITICAL") else self._stdout
        print(formatted, file=stream, flush=True)

    def close(self):
        """No-op for console handler"""
        pass


class FileHandler:
    """
    File output handler with daily rotation.

    Structure: {log_dir}/{YYYY-MM-DD}/{component}.log
    """

    def __init__(
        self,
        log_dir: Path,
        component: str,
        immediate_flush: bool = True
    ):
        self.log_dir = Path(log_dir)
        self.component = component
        self.immediate_flush = immediate_flush

        self._current_date: Optional[str] = None
        self._file: Optional[TextIO] = None
        self._file_path: Optional[Path] = None

    def _ensure_file(self, date_str: str):
        """Ensure file is open for current date"""
        if self._current_date != date_str:
            self.close()

            # Create path: logs/2025-12-04/component.log
            filename = self.component.lower().replace(" ", "_") + ".log"
            self._file_path = self.log_dir / date_str / filename
            self._file_path.parent.mkdir(parents=True, exist_ok=True)

            self._file = open(self._file_path, 'a', encoding='utf-8')
            self._current_date = date_str

    def write(
        self,
        timestamp: datetime,
        component: str,
        level: str,
        message: str,
        redis_flow: Optional[str] = None
    ):
        """Write log entry to file"""
        date_str = timestamp.strftime("%Y-%m-%d")
        self._ensure_file(date_str)

        formatted = TextFormatter.format(
            timestamp, component, level, message, redis_flow
        )

        self._file.write(formatted + "\n")

        if self.immediate_flush:
            self._file.flush()

    def close(self):
        """Close file handle"""
        if self._file:
            self._file.close()
            self._file = None
            self._current_date = None

    @property
    def file_path(self) -> Optional[Path]:
        """Get current log file path"""
        return self._file_path


__all__ = ['ConsoleHandler', 'FileHandler']
