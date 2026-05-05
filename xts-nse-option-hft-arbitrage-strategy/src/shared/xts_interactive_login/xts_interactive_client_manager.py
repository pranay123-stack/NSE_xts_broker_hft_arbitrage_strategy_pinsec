"""
XTS INTERACTIVE CLIENT MANAGER (SINGLETON)

Manages single authenticated XTS Interactive API connection for the entire
HFT system. Ensures only one login and provides shared client access to:
- Strategy Process
- OMS Process
- Execution Process
- RMS Process
- Position Manager

Usage:
    # Initialize once at system startup
    manager = XTSInteractiveClientManager.get_instance()
    manager.initialize()

    # Get client from any module (no re-login needed)
    xts = manager.get_client()
    xts.place_order(...)
    xts.get_position_daywise()
"""

import threading
from typing import Optional
from datetime import datetime


class XTSInteractiveClientManager:
    """
    Singleton manager for XTS Interactive API client.

    Ensures only one XTS Interactive login across the entire application.
    Provides authenticated client to all modules that need order execution.
    """

    _instance = None
    _lock = threading.Lock()

    def __init__(self):
        """Private constructor - use get_instance() instead."""
        if XTSInteractiveClientManager._instance is not None:
            raise RuntimeError("XTSInteractiveClientManager is a singleton! Use get_instance() instead.")

        self._xts_client = None
        self._is_initialized = False
        self._login_time = None
        self._config = None
        self._user_id = None
        self._token = None

    @classmethod
    def get_instance(cls) -> 'XTSInteractiveClientManager':
        """Get singleton instance (thread-safe with double-checked locking)."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def initialize(self, config: dict = None, force_reinit: bool = False) -> bool:
        """
        Initialize and login to XTS Interactive API.

        Args:
            config: Dict with API_KEY, API_SECRET, SOURCE, URL (optional)
            force_reinit: Force re-initialization even if already initialized

        Returns:
            True if login successful, False otherwise
        """
        with self._lock:
            if self._is_initialized and not force_reinit:
                print("XTS Interactive Client already initialized. Use force_reinit=True to re-initialize.")
                return True

            if config is None:
                try:
                    from src.shared.config import Config
                    config = {
                        "API_KEY": Config.xts_api.interactive.API_KEY,
                        "API_SECRET": Config.xts_api.interactive.API_SECRET,
                        "SOURCE": Config.xts_api.interactive.SOURCE,
                        "URL": Config.xts_api.interactive.URL
                    }
                except ImportError as e:
                    print(f"Failed to load config: {e}")
                    return False

            self._config = config
            return self._login()

    def _login(self) -> bool:
        """Perform XTS Interactive login."""
        try:
            from src.shared.xts_interactive_api.Connect import XTSConnect

            print("=" * 60)
            print("XTS INTERACTIVE API LOGIN (SINGLETON)")
            print("=" * 60)

            # Create XTSConnect instance
            self._xts_client = XTSConnect(
                apiKey=self._config["API_KEY"],
                secretKey=self._config["API_SECRET"],
                source=self._config["SOURCE"]
            )

            print(f"API Key: {self._config['API_KEY'][:10]}...")
            print(f"Source: {self._config['SOURCE']}")

            # Call interactive_login()
            response = self._xts_client.interactive_login()

            if response and response.get('type') == 'success':
                self._is_initialized = True
                self._login_time = datetime.now()
                self._token = response['result'].get('token')
                self._user_id = response['result'].get('userID')

                print("XTS Interactive Login Successful!")
                print(f"User ID: {self._user_id}")
                print(f"Token: {self._token[:20] if self._token else 'N/A'}...")
                print(f"Login Time: {self._login_time.strftime('%Y-%m-%d %H:%M:%S')}")
                print("=" * 60)
                print("Client shared across: Strategy, OMS, Execution, RMS, Position Manager")
                print("=" * 60)
                return True
            else:
                print(f"XTS Interactive Login FAILED! Response: {response}")
                self._is_initialized = False
                return False

        except ImportError as e:
            print(f"XTS Connect module not found: {e}")
            self._is_initialized = False
            return False

        except Exception as e:
            print(f"XTS Interactive Login Error: {e}")
            self._is_initialized = False
            return False

    def get_client(self) -> Optional[object]:
        """Get the authenticated XTS Interactive client."""
        if not self._is_initialized:
            print("XTS Interactive Client not initialized! Call initialize() first.")
            return None
        return self._xts_client

    def get_token(self) -> Optional[str]:
        """Get the authentication token."""
        return self._token

    def get_user_id(self) -> Optional[str]:
        """Get the user ID."""
        return self._user_id

    def is_initialized(self) -> bool:
        """Check if client is initialized and ready."""
        return self._is_initialized

    def get_login_info(self) -> dict:
        """Get login session information."""
        return {
            "is_initialized": self._is_initialized,
            "login_time": self._login_time.isoformat() if self._login_time else None,
            "api_key": self._config.get("API_KEY")[:10] + "..." if self._config else None,
            "source": self._config.get("SOURCE") if self._config else None,
            "user_id": self._user_id,
            "api_type": "INTERACTIVE"
        }

    def logout(self) -> bool:
        """Logout from XTS Interactive API."""
        with self._lock:
            if not self._is_initialized:
                return True

            try:
                if self._xts_client:
                    print("Logging out from XTS Interactive...")
                    try:
                        self._xts_client.interactive_logout()
                    except:
                        pass
                    self._xts_client = None
                    self._is_initialized = False
                    self._login_time = None
                    self._token = None
                    self._user_id = None
                    print("XTS Interactive Client logged out")
                    return True
            except Exception as e:
                print(f"Error during logout: {e}")
                return False

    @classmethod
    def reset_instance(cls):
        """Reset singleton instance (for testing)."""
        with cls._lock:
            if cls._instance:
                cls._instance.logout()
            cls._instance = None


# Convenience functions
def get_xts_interactive_client() -> Optional[object]:
    """Get XTS Interactive client (convenience function)."""
    manager = XTSInteractiveClientManager.get_instance()
    return manager.get_client()


def initialize_xts_interactive_client(config: dict = None) -> bool:
    """Initialize XTS Interactive client (convenience function)."""
    manager = XTSInteractiveClientManager.get_instance()
    return manager.initialize(config)
