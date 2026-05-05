"""
XTS Interactive Login - Shared Singleton Client Manager

Provides a singleton XTS Interactive API client shared across:
- Strategy Process
- OMS Process
- Execution Process
- RMS Process
- Position Manager

Usage:
    from src.shared.xts_interactive_login import XTSInteractiveClientManager

    # Initialize once at startup
    manager = XTSInteractiveClientManager.get_instance()
    manager.initialize()

    # Get client from any module
    xts = manager.get_client()
    xts.place_order(...)
"""

from .xts_interactive_client_manager import (
    XTSInteractiveClientManager,
    get_xts_interactive_client,
    initialize_xts_interactive_client,
)

__all__ = [
    "XTSInteractiveClientManager",
    "get_xts_interactive_client",
    "initialize_xts_interactive_client",
]
