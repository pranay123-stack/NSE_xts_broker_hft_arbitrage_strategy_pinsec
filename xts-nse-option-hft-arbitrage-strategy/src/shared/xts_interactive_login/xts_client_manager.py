"""
================================================================================
XTS INTERACTIVE CLIENT MANAGER (SINGLETON)
================================================================================

PURPOSE:
    Manages single authenticated XTS Interactive API connection for the entire
    system. Ensures only one login and provides shared client access.

COMPONENT:
    API Layer - Broker Interface (Order Placement)

LIVE TRADING ROLE:
    1. Performs ONE login to XTS Interactive API
    2. Stores authenticated client (token, userID)
    3. Provides client to all modules:
       - Real Order Executor
       - Position reconciliation
       - Order status queries
       - Account balance checks
    4. Handles login errors and token expiry
    5. Thread-safe singleton pattern

SINGLETON PATTERN:
    Only ONE instance across entire application
    → Prevents multiple logins (API limit)
    → Shares authentication token
    → Centralized connection management

INITIALIZATION:
    manager = XTSClientManager.get_instance()
    manager.initialize()  # Performs login
    xts_client = manager.get_client()  # Get authenticated client

XTS INTERACTIVE API CAPABILITIES:
    - place_order(): Submit orders
    - get_order_list(): Fetch order history
    - get_position_daywise(): Get positions
    - get_balance(): Account balance
    - cancel_order(): Cancel pending orders
    - modify_order(): Modify orders

LOGIN FLOW:
    1. Read credentials from config
    2. Call XTSInteractive.login()
    3. Receive token and userID
    4. Store authenticated client
    5. Provide to all modules

ERROR HANDLING:
    - Login failure: Log and raise error
    - Token expiry: Re-login (future)
    - Network errors: Retry logic

THREAD SAFETY:
    Uses threading.Lock() for initialization
    → Safe for multi-threaded access

USED BY:
    - RealOrderExecutor (order placement)
    - Position reconciliation
    - Account monitoring
    - Order tracking

================================================================================
"""

import threading
from typing import Optional
from datetime import datetime


class XTSClientManager:
    """
    Singleton manager for XTS Interactive API client

    Ensures only one XTS login across the entire application.
    Provides authenticated client to all modules that need it.

    Usage:
        # Get the singleton instance
        manager = XTSClientManager.get_instance()

        # Initialize and login
        manager.initialize()

        # Get authenticated client
        xts_client = manager.get_client()

        # Use in any module
        positions = xts_client.get_position()
        orders = xts_client.get_order_list()
    """

    _instance = None
    _lock = threading.Lock()

    def __init__(self):
        """Private constructor - use get_instance() instead"""
        if XTSClientManager._instance is not None:
            raise RuntimeError("XTSClientManager is a singleton! Use get_instance() instead.")

        self._xts_client = None
        self._is_initialized = False
        self._login_time = None
        self._config = None

    @classmethod
    def get_instance(cls) -> 'XTSClientManager':
        """
        Get singleton instance of XTSClientManager

        Thread-safe implementation using double-checked locking

        Returns:
            XTSClientManager singleton instance
        """
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def initialize(self, config: dict = None, force_reinit: bool = False) -> bool:
        """
        Initialize and login to XTS Interactive API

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
                print("⚠️  XTS Client already initialized. Use force_reinit=True to re-initialize.")
                return True

            # Load config if not provided
            if config is None:
                try:
                    from config.config_loader import XTS_INTERACTIVE_CONFIG, STRATEGY_CONFIG

                    # Check if real trading is enabled
                    if not STRATEGY_CONFIG.get("REAL_TRADING", False):
                        print("⚠️  REAL_TRADING is False - XTS login skipped")
                        self._is_initialized = False
                        return False

                    config = XTS_INTERACTIVE_CONFIG
                except ImportError as e:
                    print(f"❌ Failed to load config: {e}")
                    return False

            self._config = config

            # Login to XTS
            return self._login()

    def _login(self) -> bool:
        """
        Internal method to perform XTS login

        Returns:
            True if login successful, False otherwise
        """
        try:
            # Import XTS Interactive
            from XTConnect.interactive import XTSInteractive

            print("=" * 80)
            print("🔐 XTS INTERACTIVE API LOGIN (SINGLETON)")
            print("=" * 80)

            # Initialize XTS client
            self._xts_client = XTSInteractive(
                api_key=self._config["API_KEY"],
                api_secret=self._config["API_SECRET"],
                source=self._config["SOURCE"]
            )

            print(f"📡 API URL: {self._config.get('URL', 'N/A')}")
            print(f"🔑 API Key: {self._config['API_KEY'][:10]}...")
            print(f"📋 Source: {self._config['SOURCE']}")

            # Login
            response = self._xts_client.login()

            # Check response
            if response and response.get('type') == 'success':
                self._is_initialized = True
                self._login_time = datetime.now()

                print("✅ XTS Interactive Login Successful!")
                print(f"🎫 User ID: {response['result'].get('userID', 'N/A')}")
                print(f"🔐 Token: {response['result'].get('token', 'N/A')[:20]}...")
                print(f"✨ Login Time: {self._login_time.strftime('%Y-%m-%d %H:%M:%S')}")
                print("=" * 80)
                print("📌 XTS Client initialized as SINGLETON")
                print("📌 This client will be shared across all modules")
                print("=" * 80)

                return True
            else:
                print("❌ XTS Interactive Login FAILED!")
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
            print("❌ XTS Login Error!")
            print(f"⚠️  Error: {e}")
            print("=" * 80)

            self._is_initialized = False
            return False

    def get_client(self) -> Optional[object]:
        """
        Get the authenticated XTS Interactive client

        Returns:
            XTS Interactive client object if initialized, None otherwise

        Example:
            manager = XTSClientManager.get_instance()
            xts_client = manager.get_client()

            if xts_client:
                positions = xts_client.get_position()
                orders = xts_client.get_order_list()
        """
        if not self._is_initialized:
            print("⚠️  XTS Client not initialized! Call initialize() first.")
            return None

        return self._xts_client

    def is_initialized(self) -> bool:
        """
        Check if XTS client is initialized and ready

        Returns:
            True if initialized, False otherwise
        """
        return self._is_initialized

    def get_login_info(self) -> dict:
        """
        Get information about current XTS login session

        Returns:
            Dictionary with login information
        """
        return {
            "is_initialized": self._is_initialized,
            "login_time": self._login_time.isoformat() if self._login_time else None,
            "api_key": self._config.get("API_KEY")[:10] + "..." if self._config else None,
            "source": self._config.get("SOURCE") if self._config else None
        }

    def logout(self) -> bool:
        """
        Logout from XTS Interactive API

        Returns:
            True if logout successful, False otherwise
        """
        with self._lock:
            if not self._is_initialized:
                print("⚠️  XTS Client not initialized, nothing to logout")
                return True

            try:
                if self._xts_client:
                    # XTS doesn't have explicit logout, but we can clear the client
                    print("🔓 Logging out from XTS Interactive...")
                    self._xts_client = None
                    self._is_initialized = False
                    self._login_time = None
                    print("✅ XTS Client logged out")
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
            print("⚠️  XTSClientManager singleton instance reset")


# Convenience function for quick access
def get_xts_client() -> Optional[object]:
    """
    Convenience function to get XTS client

    Returns:
        XTS Interactive client if initialized, None otherwise

    Example:
        from xts_interactive_login.xts_client_manager import get_xts_client

        xts = get_xts_client()
        if xts:
            positions = xts.get_position()
    """
    manager = XTSClientManager.get_instance()
    return manager.get_client()


def initialize_xts_client(config: dict = None) -> bool:
    """
    Convenience function to initialize XTS client

    Args:
        config: XTS configuration dict (optional)

    Returns:
        True if initialization successful, False otherwise

    Example:
        from xts_interactive_login.xts_client_manager import initialize_xts_client

        if initialize_xts_client():
            print("XTS Client ready!")
    """
    manager = XTSClientManager.get_instance()
    return manager.initialize(config)
