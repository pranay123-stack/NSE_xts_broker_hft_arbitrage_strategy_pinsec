"""
Error Context
=============
Error context tracking and correlation for distributed tracing.
"""

import uuid
import threading
import traceback
from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List
from contextlib import contextmanager

from .error_codes import ErrorCode


@dataclass
class ErrorContext:
    """
    Context information for an error.

    Captures all relevant information about an error for
    debugging, logging, and monitoring purposes.
    """
    error_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    correlation_id: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.now)

    # Error details
    error_code: Optional[ErrorCode] = None
    error_type: str = ""
    error_message: str = ""
    stack_trace: str = ""

    # Location
    component: str = ""
    process_name: str = ""
    function_name: str = ""
    file_name: str = ""
    line_number: int = 0

    # Request context
    request_data: Dict[str, Any] = field(default_factory=dict)

    # Recovery
    recoverable: bool = True
    recovery_attempted: bool = False
    recovery_status: str = ""
    retry_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for logging/serialization"""
        return {
            'error_id': self.error_id,
            'correlation_id': self.correlation_id,
            'timestamp': self.timestamp.isoformat(),
            'error_code': self.error_code.value if self.error_code else None,
            'error_type': self.error_type,
            'error_message': self.error_message,
            'stack_trace': self.stack_trace,
            'component': self.component,
            'process_name': self.process_name,
            'function_name': self.function_name,
            'file_name': self.file_name,
            'line_number': self.line_number,
            'request_data': self.request_data,
            'recoverable': self.recoverable,
            'recovery_attempted': self.recovery_attempted,
            'recovery_status': self.recovery_status,
            'retry_count': self.retry_count,
        }

    def to_log_string(self) -> str:
        """Format for log output"""
        parts = [
            f"[{self.error_id}]",
            f"[{self.error_type}]",
            self.error_message,
        ]
        if self.component:
            parts.insert(1, f"[{self.component}]")
        if self.correlation_id:
            parts.insert(0, f"[CID:{self.correlation_id}]")
        return " ".join(parts)


# Thread-local storage for correlation ID
_context_local = threading.local()


def get_correlation_id() -> Optional[str]:
    """Get current correlation ID from thread-local storage"""
    return getattr(_context_local, 'correlation_id', None)


def set_correlation_id(correlation_id: str):
    """Set correlation ID in thread-local storage"""
    _context_local.correlation_id = correlation_id


def generate_correlation_id() -> str:
    """Generate a new correlation ID"""
    return str(uuid.uuid4())


@contextmanager
def correlation_scope(correlation_id: Optional[str] = None):
    """
    Context manager for correlation ID scope.

    Usage:
        with correlation_scope() as cid:
            # All errors within this scope will have this correlation ID
            process_request()
    """
    old_id = get_correlation_id()
    new_id = correlation_id or generate_correlation_id()
    set_correlation_id(new_id)
    try:
        yield new_id
    finally:
        if old_id:
            set_correlation_id(old_id)
        else:
            _context_local.correlation_id = None


def build_error_context(
    exception: Exception,
    component: str = "",
    process_name: str = "",
    request_data: Optional[Dict[str, Any]] = None
) -> ErrorContext:
    """
    Build ErrorContext from an exception.

    Args:
        exception: The exception that occurred
        component: Component name (OMS, Strategy, etc.)
        process_name: Process name
        request_data: Optional request data for context

    Returns:
        ErrorContext with all details populated
    """
    # Get stack trace
    tb = traceback.extract_tb(exception.__traceback__)
    last_frame = tb[-1] if tb else None

    # Get error code if HFTException
    error_code = None
    recoverable = True
    if hasattr(exception, 'code'):
        error_code = exception.code
    if hasattr(exception, 'recoverable'):
        recoverable = exception.recoverable

    return ErrorContext(
        correlation_id=get_correlation_id(),
        error_code=error_code,
        error_type=type(exception).__name__,
        error_message=str(exception),
        stack_trace=traceback.format_exc(),
        component=component,
        process_name=process_name,
        function_name=last_frame.name if last_frame else "",
        file_name=last_frame.filename if last_frame else "",
        line_number=last_frame.lineno if last_frame else 0,
        request_data=request_data or {},
        recoverable=recoverable,
    )


class ErrorTracker:
    """
    Track errors for monitoring and alerting.

    Thread-safe error tracking with:
    - Recent errors buffer (circular)
    - Error counts by type
    - Error rate calculation
    """

    def __init__(self, max_recent: int = 100):
        self._lock = threading.Lock()
        self._recent_errors: List[ErrorContext] = []
        self._max_recent = max_recent
        self._error_counts: Dict[str, int] = {}
        self._start_time = datetime.now()

    def record(self, context: ErrorContext):
        """Record an error"""
        with self._lock:
            # Add to recent errors (circular buffer)
            self._recent_errors.append(context)
            if len(self._recent_errors) > self._max_recent:
                self._recent_errors.pop(0)

            # Update counts
            error_type = context.error_type
            self._error_counts[error_type] = self._error_counts.get(error_type, 0) + 1

    def get_recent_errors(self, limit: int = 10) -> List[ErrorContext]:
        """Get recent errors"""
        with self._lock:
            return list(self._recent_errors[-limit:])

    def get_error_counts(self) -> Dict[str, int]:
        """Get error counts by type"""
        with self._lock:
            return dict(self._error_counts)

    def get_total_errors(self) -> int:
        """Get total error count"""
        with self._lock:
            return sum(self._error_counts.values())

    def get_error_rate(self) -> float:
        """Get errors per minute since start"""
        elapsed = (datetime.now() - self._start_time).total_seconds()
        if elapsed < 1:
            return 0.0
        return (self.get_total_errors() / elapsed) * 60

    def clear(self):
        """Clear all tracked errors"""
        with self._lock:
            self._recent_errors.clear()
            self._error_counts.clear()
            self._start_time = datetime.now()

    def get_stats(self) -> Dict[str, Any]:
        """Get error statistics"""
        return {
            'total_errors': self.get_total_errors(),
            'error_rate_per_min': round(self.get_error_rate(), 2),
            'errors_by_type': self.get_error_counts(),
            'recent_count': len(self._recent_errors),
            'tracking_since': self._start_time.isoformat(),
        }


# Global error tracker instance
_global_tracker = ErrorTracker()


def get_error_tracker() -> ErrorTracker:
    """Get global error tracker"""
    return _global_tracker


__all__ = [
    'ErrorContext',
    'ErrorTracker',
    'get_correlation_id',
    'set_correlation_id',
    'generate_correlation_id',
    'correlation_scope',
    'build_error_context',
    'get_error_tracker',
]
