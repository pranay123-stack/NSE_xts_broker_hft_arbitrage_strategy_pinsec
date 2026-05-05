

import threading
from typing import Optional
from datetime import datetime


class XTSMarketDataClientManager:
    """
    Singleton manager for XTS Market Data API client

    Ensures only one XTS Market Data login across the entire application.
    Provides authenticated client to all modules that need market data.

    Usage:
        # Get the singleton instance
        manager = XTSMarketDataClientManager.get_instance()

        # Initialize and login
        manager.initialize()

        # Get authenticated client
        xts_marketdata = manager.get_client()

        # Use in any module
        quotes = xts_marketdata.get_quote(instruments)
        ticks = xts_marketdata.subscribe(instruments)
    """

    _instance = None
    _lock = threading.Lock()

    def __init__(self):
        """Private constructor - use get_instance() instead"""
        if XTSMarketDataClientManager._instance is not None:
            raise RuntimeError("XTSMarketDataClientManager is a singleton! Use get_instance() instead.")

        self._xts_marketdata_client = None
        self._is_initialized = False
        self._login_time = None
        self._config = None

    @classmethod
    def get_instance(cls) -> 'XTSMarketDataClientManager':
        """
        Get singleton instance of XTSMarketDataClientManager

        Thread-safe implementation using double-checked locking

        Returns:
            XTSMarketDataClientManager singleton instance
        """
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def initialize(self, config: dict = None, force_reinit: bool = False) -> bool:
        """
        Initialize and login to XTS Market Data API

        Args:
            config: XTS configuration dict with API_KEY, API_SECRET, SOURCE
                   If None, will load from config/config_arbitrage.py
            force_reinit: Force re-initialization even if already initialized

        Returns:
            True if login successful, False otherwise
        """
        with self._lock:
            # Skip if already initialized
            if self._is_initialized and not force_reinit:
                print("⚠️  XTS Market Data Client already initialized. Use force_reinit=True to re-initialize.")
                return True

            # Load config if not provided
            if config is None:
                try:
                    from src.shared.config import Config
                    config = {
                        "API_KEY": Config.xts_api.market_data.API_KEY,
                        "API_SECRET": Config.xts_api.market_data.API_SECRET,
                        "SOURCE": Config.xts_api.market_data.SOURCE,
                        "URL": Config.xts_api.market_data.URL
                    }
                except ImportError as e:
                    print(f"❌ Failed to load config: {e}")
                    return False

            self._config = config

            # Login to XTS Market Data
            return self._login()

    def _login(self) -> bool:
        """
        Internal method to perform XTS Market Data login

        Returns:
            True if login successful, False otherwise
        """
        try:
            # Import XTS Market Data API (local module)
            try:
                from src.shared.xts_market_data_api.Connect import XTSConnect
                print("✅ Using local XTS API module")
            except ImportError:
                # Fallback to pip installed XTConnect
                from XTConnect.marketdata import XTSMarketData as XTSConnect
                print("✅ Using pip-installed XTConnect module")

            print("=" * 80)
            print("🔐 XTS MARKET DATA API LOGIN (SINGLETON)")
            print("=" * 80)

            # Initialize XTS Market Data client
            self._xts_marketdata_client = XTSConnect(
                apiKey=self._config["API_KEY"],
                secretKey=self._config["API_SECRET"],
                source=self._config["SOURCE"]
            )

            print(f"📡 API URL: {self._config.get('URL', 'N/A')}")
            print(f"🔑 API Key: {self._config['API_KEY'][:10]}...")
            print(f"📋 Source: {self._config['SOURCE']}")

            # Login
            response = self._xts_marketdata_client.marketdata_login()

            # Check response
            if response and response.get('type') == 'success':
                self._is_initialized = True
                self._login_time = datetime.now()

                print("✅ XTS Market Data Login Successful!")
                print(f"🎫 User ID: {response['result'].get('userID', 'N/A')}")
                print(f"🔐 Token: {response['result'].get('token', 'N/A')[:20]}...")
                print(f"✨ Login Time: {self._login_time.strftime('%Y-%m-%d %H:%M:%S')}")
                print("=" * 80)
                print("📌 XTS Market Data Client initialized as SINGLETON")
                print("📌 This client will be shared across all modules")
                print("=" * 80)

                return True
            else:
                print("❌ XTS Market Data Login FAILED!")
                print(f"⚠️  Response: {response}")
                print("=" * 80)

                self._is_initialized = False
                return False

        except ImportError as e:
            print("❌ XTConnect module not found!")
            print("📦 Install using: pip install XTConnect")
            print(f"⚠️  Error: {e}")
            print("=" * 80)

            self._is_initialized = False
            return False

        except Exception as e:
            print("❌ XTS Market Data Login Error!")
            print(f"⚠️  Error: {e}")
            print("=" * 80)

            self._is_initialized = False
            return False

    def get_client(self) -> Optional[object]:
        """
        Get the authenticated XTS Market Data client

        Returns:
            XTS Market Data client object if initialized, None otherwise

        Example:
            manager = XTSMarketDataClientManager.get_instance()
            xts_md = manager.get_client()

            if xts_md:
                quotes = xts_md.get_quote(instruments)
                depth = xts_md.get_market_depth(instrument_id)
        """
        if not self._is_initialized:
            print("⚠️  XTS Market Data Client not initialized! Call initialize() first.")
            return None

        return self._xts_marketdata_client

    def is_initialized(self) -> bool:
        """
        Check if XTS Market Data client is initialized and ready

        Returns:
            True if initialized, False otherwise
        """
        return self._is_initialized

    def get_login_info(self) -> dict:
        """
        Get information about current XTS Market Data login session

        Returns:
            Dictionary with login information
        """
        return {
            "is_initialized": self._is_initialized,
            "login_time": self._login_time.isoformat() if self._login_time else None,
            "api_key": self._config.get("API_KEY")[:10] + "..." if self._config else None,
            "source": self._config.get("SOURCE") if self._config else None,
            "api_type": "MARKET_DATA"
        }

    def logout(self) -> bool:
        """
        Logout from XTS Market Data API

        Returns:
            True if logout successful, False otherwise
        """
        with self._lock:
            if not self._is_initialized:
                print("⚠️  XTS Market Data Client not initialized, nothing to logout")
                return True

            try:
                if self._xts_marketdata_client:
                    print("🔓 Logging out from XTS Market Data...")
                    self._xts_marketdata_client = None
                    self._is_initialized = False
                    self._login_time = None
                    print("✅ XTS Market Data Client logged out")
                    return True
            except Exception as e:
                print(f"⚠️  Error during logout: {e}")
                return False

    @classmethod
    def reset_instance(cls):
        """
        Reset singleton instance (mainly for testing)

        WARNING: Use with caution! This will invalidate all references
        to the previous instance.
        """
        with cls._lock:
            if cls._instance:
                cls._instance.logout()
            cls._instance = None
            print("⚠️  XTSMarketDataClientManager singleton instance reset")


# Convenience function for quick access
def get_xts_marketdata_client() -> Optional[object]:
    """
    Convenience function to get XTS Market Data client

    Returns:
        XTS Market Data client if initialized, None otherwise

    Example:
        from xts_marketdata_login.xts_marketdata_client_manager import get_xts_marketdata_client

        xts_md = get_xts_marketdata_client()
        if xts_md:
            quotes = xts_md.get_quote(instruments)
            depth = xts_md.get_market_depth(instrument_id)
    """
    manager = XTSMarketDataClientManager.get_instance()
    return manager.get_client()


def initialize_xts_marketdata_client(config: dict = None) -> bool:
    """
    Convenience function to initialize XTS Market Data client

    Args:
        config: XTS configuration dict (optional)

    Returns:
        True if initialization successful, False otherwise

    Example:
        from xts_marketdata_login.xts_marketdata_client_manager import initialize_xts_marketdata_client

        if initialize_xts_marketdata_client():
            print("XTS Market Data Client ready!")
    """
    manager = XTSMarketDataClientManager.get_instance()
    return manager.initialize(config)
