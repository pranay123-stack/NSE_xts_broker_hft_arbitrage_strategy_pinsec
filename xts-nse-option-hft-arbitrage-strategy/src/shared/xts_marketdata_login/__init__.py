"""
XTS Market Data Login Module - Singleton client manager for XTS Market Data API.

Provides:
    - XTSMarketDataClientManager: Singleton manager for XTS Market Data API client
    - get_xts_marketdata_client: Convenience function to get authenticated client
    - initialize_xts_marketdata_client: Convenience function to initialize client
"""

from .xts_marketdata_client_manager import (
    XTSMarketDataClientManager,
    get_xts_marketdata_client,
    initialize_xts_marketdata_client,
)

__all__ = [
    "XTSMarketDataClientManager",
    "get_xts_marketdata_client",
    "initialize_xts_marketdata_client",
]
