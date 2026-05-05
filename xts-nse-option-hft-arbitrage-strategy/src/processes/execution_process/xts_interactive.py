"""XTS Interactive - Uses shared singleton XTS Interactive Client Manager.

This module provides a wrapper around the shared XTS Interactive API client.
The actual authentication and client management is handled by XTSInteractiveClientManager
to ensure only ONE login across the entire system.
"""

import socketio
from typing import Optional, Callable, Dict
from src.shared.xts_interactive_login import (
    XTSInteractiveClientManager,
    get_xts_interactive_client,
    initialize_xts_interactive_client,
)
from .config import ExecutionConfig


class XTSInteractive:
    """XTS Interactive API wrapper using shared singleton client.

    Uses XTSInteractiveClientManager to:
    - Ensure single login across system
    - Share token and authenticated client
    - Provide WebSocket for order updates
    """

    def __init__(self, on_order_update: Callable, logger=None):
        """
        Args:
            on_order_update: Callback when order update received
            logger: Logger instance
        """
        self.on_order_update = on_order_update
        self.logger = logger
        self.sio: Optional[socketio.Client] = None
        self._connected = False
        self._manager = XTSInteractiveClientManager.get_instance()

    def authenticate(self) -> bool:
        """Authenticate using shared singleton manager.

        If already authenticated, returns True without re-login.
        """
        try:
            # Check if already initialized
            if self._manager.is_initialized():
                if self.logger:
                    self.logger.info("XTS Interactive already authenticated (shared session)")
                return True

            # Initialize the shared client
            success = initialize_xts_interactive_client()

            if success:
                if self.logger:
                    self.logger.info("XTS Interactive authenticated via shared manager")
                return True
            else:
                if self.logger:
                    self.logger.error("XTS Interactive authentication failed")
                return False

        except Exception as e:
            if self.logger:
                self.logger.error(f"Auth error: {e}")
            return False

    def connect_websocket(self) -> bool:
        """Connect to WebSocket for order updates."""
        token = self._manager.get_token()
        if not token:
            if self.logger:
                self.logger.error("Cannot connect WebSocket: No token available")
            return False

        try:
            self.sio = socketio.Client()
            self._setup_handlers()

            # Get base URL from config
            base_url = ExecutionConfig.BASE_URL

            self.sio.connect(
                base_url,
                headers={"Authorization": token},
                transports=["websocket"]
            )
            self._connected = True

            if self.logger:
                self.logger.info("XTS Interactive WebSocket connected")

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"WebSocket connect failed: {e}")
            return False

    def disconnect(self) -> None:
        """Disconnect WebSocket only (keep shared client active)."""
        if self.sio:
            try:
                self.sio.disconnect()
            except Exception:
                pass
        self._connected = False

        if self.logger:
            self.logger.info("XTS Interactive WebSocket disconnected")

    def _setup_handlers(self) -> None:
        """Setup WebSocket event handlers."""

        @self.sio.on("order")
        def on_order(data):
            self.on_order_update(data)

        @self.sio.on("trade")
        def on_trade(data):
            self.on_order_update(data)

        @self.sio.on("disconnect")
        def on_disconnect():
            self._connected = False
            if self.logger:
                self.logger.warning("WebSocket disconnected")

    def get_client(self):
        """Get the authenticated XTS client for API calls."""
        return get_xts_interactive_client()

    def get_token(self) -> Optional[str]:
        """Get authentication token."""
        return self._manager.get_token()

    def get_headers(self) -> Dict[str, str]:
        """Get auth headers for API calls."""
        token = self._manager.get_token()
        return {"Authorization": token} if token else {}

    @property
    def is_connected(self) -> bool:
        return self._connected and self._manager.is_initialized()

    def place_order(self, order_request: dict) -> dict:
        """Place order using shared XTS client.

        Args:
            order_request: Dict containing order parameters

        Returns:
            XTS API response dict
        """
        client = self.get_client()
        if not client:
            return {"type": "error", "description": "XTS client not available"}

        try:
            response = client.place_order(
                exchangeSegment=order_request.get("exchangeSegment", "NSEFO"),
                exchangeInstrumentID=order_request.get("exchangeInstrumentID"),
                productType=order_request.get("productType", ExecutionConfig.PRODUCT_TYPE),
                orderType=order_request.get("orderType", ExecutionConfig.ORDER_TYPE),
                orderSide=order_request.get("orderSide"),
                timeInForce=order_request.get("timeInForce", ExecutionConfig.TIME_IN_FORCE),
                disclosedQuantity=order_request.get("disclosedQuantity", 0),
                orderQuantity=order_request.get("orderQuantity"),
                limitPrice=order_request.get("limitPrice", 0),
                stopPrice=order_request.get("stopPrice", 0),
                orderUniqueIdentifier=order_request.get("orderUniqueIdentifier", ""),
                apiOrderSource="API"
            )
            return response
        except Exception as e:
            if self.logger:
                self.logger.error(f"Place order error: {e}")
            return {"type": "error", "description": str(e)}

    def modify_order(
        self,
        app_order_id: str,
        modified_order_quantity: int = None,
        modified_limit_price: float = None,
        modified_stop_price: float = None,
        modified_order_type: str = None,
        modified_product_type: str = None,
        order_unique_identifier: str = ""
    ) -> dict:
        """Modify existing order using shared XTS client."""
        client = self.get_client()
        if not client:
            return {"type": "error", "description": "XTS client not available"}

        try:
            response = client.modify_order(
                appOrderID=app_order_id,
                modifiedProductType=modified_product_type,
                modifiedOrderType=modified_order_type,
                modifiedOrderQuantity=modified_order_quantity,
                modifiedDisclosedQuantity=0,
                modifiedLimitPrice=modified_limit_price,
                modifiedStopPrice=modified_stop_price,
                modifiedTimeInForce=ExecutionConfig.TIME_IN_FORCE,
                orderUniqueIdentifier=order_unique_identifier
            )
            return response
        except Exception as e:
            if self.logger:
                self.logger.error(f"Modify order error: {e}")
            return {"type": "error", "description": str(e)}

    def cancel_order(self, app_order_id: str, order_unique_identifier: str = "") -> dict:
        """Cancel order using shared XTS client."""
        client = self.get_client()
        if not client:
            return {"type": "error", "description": "XTS client not available"}

        try:
            response = client.cancel_order(
                appOrderID=app_order_id,
                orderUniqueIdentifier=order_unique_identifier
            )
            return response
        except Exception as e:
            if self.logger:
                self.logger.error(f"Cancel order error: {e}")
            return {"type": "error", "description": str(e)}

    def get_order_book(self) -> dict:
        """Get order book using shared XTS client."""
        client = self.get_client()
        if not client:
            return {"type": "error", "description": "XTS client not available"}

        try:
            return client.get_order_book()
        except Exception as e:
            if self.logger:
                self.logger.error(f"Get order book error: {e}")
            return {"type": "error", "description": str(e)}

    def get_trade_book(self) -> dict:
        """Get trade book using shared XTS client."""
        client = self.get_client()
        if not client:
            return {"type": "error", "description": "XTS client not available"}

        try:
            return client.get_trade()
        except Exception as e:
            if self.logger:
                self.logger.error(f"Get trade book error: {e}")
            return {"type": "error", "description": str(e)}

    def get_positions_daywise(self) -> dict:
        """Get day-wise positions using shared XTS client."""
        client = self.get_client()
        if not client:
            return {"type": "error", "description": "XTS client not available"}

        try:
            return client.get_position_daywise()
        except Exception as e:
            if self.logger:
                self.logger.error(f"Get positions error: {e}")
            return {"type": "error", "description": str(e)}

    def get_positions_netwise(self) -> dict:
        """Get net-wise positions using shared XTS client."""
        client = self.get_client()
        if not client:
            return {"type": "error", "description": "XTS client not available"}

        try:
            return client.get_position_netwise()
        except Exception as e:
            if self.logger:
                self.logger.error(f"Get positions error: {e}")
            return {"type": "error", "description": str(e)}

    def get_balance(self) -> dict:
        """Get account balance using shared XTS client."""
        client = self.get_client()
        if not client:
            return {"type": "error", "description": "XTS client not available"}

        try:
            return client.get_balance()
        except Exception as e:
            if self.logger:
                self.logger.error(f"Get balance error: {e}")
            return {"type": "error", "description": str(e)}
