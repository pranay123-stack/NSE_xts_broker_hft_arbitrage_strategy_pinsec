"""XTS WebSocket - Single responsibility: Connect to XTS and receive ticks."""

import socketio
import requests
import zlib
from typing import Callable, Optional, List
from .config import MarketDataConfig
from src.shared.xts_market_data_api.TouchlineEvent import Touchline
from src.shared.xts_market_data_api.binary_reader import BinaryReader


class XTSWebSocket:
    """XTS MarketData WebSocket connection."""

    def __init__(self, on_tick: Callable, logger=None):
        """
        Args:
            on_tick: Callback when tick received
            logger: Logger instance
        """
        self.on_tick = on_tick
        self.logger = logger
        self.sio: Optional[socketio.Client] = None
        self.token: Optional[str] = None
        self.user_id: Optional[str] = None
        self._connected = False

    def connect(self, token: str, user_id: str) -> bool:
        """Connect to XTS WebSocket with correct path for binary market data."""
        self.token = token
        self.user_id = user_id

        try:
            self.sio = socketio.Client(logger=False, engineio_logger=False)
            self._setup_handlers()

            # Build connection URL with required parameters (same as v3)
            broadcast_mode = getattr(MarketDataConfig, 'BROADCAST_MODE', 'Full')
            connection_url = (
                f"{MarketDataConfig.BASE_URL}/?token={token}"
                f"&userID={user_id}"
                f"&publishFormat=JSON"
                f"&broadcastMode={broadcast_mode}"
            )

            if self.logger:
                self.logger.info(f"Connecting to {MarketDataConfig.BASE_URL}...")

            self.sio.connect(
                connection_url,
                transports=["websocket"],
                socketio_path="apibinarymarketdata/socket.io"
            )
            self._connected = True

            if self.logger:
                self.logger.info("XTS WebSocket connected")

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"WebSocket connect failed: {e}")
            return False

    def disconnect(self) -> None:
        """Disconnect from XTS WebSocket."""
        if self.sio:
            try:
                self.sio.disconnect()
            except Exception:
                pass
        self._connected = False

        if self.logger:
            self.logger.info("XTS WebSocket disconnected")

    def subscribe(self, instrument_ids: List[int], exchange: str = "NSE") -> bool:
        """Subscribe to instruments via REST API."""
        if not self._connected or not self.token:
            return False

        try:
            # Exchange segments: 1=NSE_CM (cash), 2=NSE_FO (futures/options)
            segment = 1 if exchange == "NSE" else 2
            instruments = [
                {"exchangeSegment": segment, "exchangeInstrumentID": i}
                for i in instrument_ids
            ]

            # Use REST API for subscription (not socket.io emit)
            response = requests.post(
                f"{MarketDataConfig.BASE_URL}/apibinarymarketdata/instruments/subscription",
                json={
                    "instruments": instruments,
                    "xtsMessageCode": 1501
                },
                headers={
                    "Authorization": self.token,
                    "Content-Type": "application/json"
                }
            )

            if response.status_code == 200:
                data = response.json()
                if data.get("type") == "success":
                    if self.logger:
                        self.logger.info(f"Subscribed to {len(instrument_ids)} instruments via REST API")
                    return True

            if self.logger:
                self.logger.error(f"Subscribe failed: {response.text}")
            return False

        except Exception as e:
            if self.logger:
                self.logger.error(f"Subscribe failed: {e}")
            return False

    def unsubscribe(self, instrument_ids: List[int], exchange: str = "NSE") -> bool:
        """Unsubscribe from instruments."""
        if not self._connected:
            return False

        try:
            instruments = [
                {"exchangeSegment": 1 if exchange == "NSE" else 2, "exchangeInstrumentID": i}
                for i in instrument_ids
            ]

            self.sio.emit("unsubscribe", {
                "instruments": instruments,
                "xtsMessageCode": 1501
            })

            if self.logger:
                self.logger.info(f"Unsubscribed from {len(instrument_ids)} instruments")

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Unsubscribe failed: {e}")
            return False

    def _setup_handlers(self) -> None:
        """Setup socket event handlers."""

        @self.sio.on("connect")
        def on_connect():
            if self.logger:
                self.logger.info("WebSocket connected event")

        @self.sio.on("disconnect")
        def on_disconnect():
            self._connected = False
            if self.logger:
                self.logger.warning("WebSocket disconnected event")

        @self.sio.on("1501-json-full")
        def on_tick_json(data):
            """Handle JSON tick data (Full mode)."""
            if self.logger:
                self.logger.info(f"Received 1501-json-full tick: {data.get('ExchangeInstrumentID', 'N/A')}")
            self.on_tick(data)

        @self.sio.on("1501-json-partial")
        def on_tick_partial(data):
            """Handle partial JSON tick data."""
            if self.logger:
                self.logger.info(f"Received 1501-json-partial tick")
            self.on_tick(data)

        @self.sio.on("xts-binary-packet")
        def on_binary_packet(data):
            """Handle binary tick data - process using TouchlineEvent."""
            try:
                if self.logger:
                    self.logger.info(f"Received xts-binary-packet: {len(data)} bytes")
                self._process_binary_packet(data)
            except Exception as e:
                if self.logger:
                    self.logger.error(f"Binary packet error: {e}")

        @self.sio.on("*")
        def on_any_event(event, data=None):
            """Catch-all handler to debug any event."""
            if self.logger and event not in ["connect", "disconnect", "1501-json-full", "1501-json-partial", "xts-binary-packet"]:
                self.logger.info(f"Socket event received: {event}")

    def _decompress_data(self, compressed_data: bytes) -> bytes:
        """Decompress GZIP data."""
        try:
            return zlib.decompress(compressed_data, -zlib.MAX_WBITS)
        except Exception:
            return compressed_data

    def _process_binary_packet(self, data: bytes) -> None:
        """Process binary tick packet from XTS."""
        try:
            byte_array = bytearray(data)
            data_length = len(byte_array)
            offset = 0

            while offset < data_length:
                try:
                    if offset + 1 > data_length:
                        break

                    next_data = byte_array[offset:data_length]
                    reader = BinaryReader(next_data)
                    is_compressed = reader.read_int8()
                    offset += 1

                    if is_compressed == 1:
                        if offset + 16 > data_length:
                            break

                        next_data = byte_array[offset:data_length]
                        reader = BinaryReader(next_data)

                        message_code = reader.read_uint16()
                        exchange_segment = reader.read_int16()
                        exchange_instrument_id = reader.read_int32()
                        book_type = reader.read_int16()
                        market_type = reader.read_int16()
                        uncompressed_size = reader.read_uint16()
                        compressed_size = reader.read_uint16()
                        offset += 16

                        if offset + compressed_size > data_length:
                            break

                        compressed_data = byte_array[offset:(offset + compressed_size)]
                        decompressed = self._decompress_data(compressed_data)
                        decompressed_reader = BinaryReader(bytearray(decompressed))
                        offset += compressed_size

                        message_code_str = str(decompressed_reader.read_uint16())

                        # Process touchline data (1501)
                        if message_code_str == "1501":
                            self._process_touchline(decompressed_reader, exchange_instrument_id)

                except Exception as e:
                    offset += 1
                    if offset >= data_length:
                        break
                    continue

        except Exception as e:
            if self.logger:
                self.logger.error(f"Binary packet handler error: {e}")

    def _process_touchline(self, reader: BinaryReader, instrument_id: int) -> None:
        """Process touchline (1501) tick data."""
        try:
            # Touchline.deserialize is a static method that returns a dict
            data = Touchline.deserialize(reader, 0)
            touchline = data.get("TOUCHLINE", {})

            # Convert to tick dict format expected by on_tick callback
            bid_data = touchline.get("Bid", {})
            ask_data = touchline.get("Ask", {})

            tick_data = {
                "ExchangeInstrumentID": touchline.get("exchangeInstrumentId", instrument_id),
                "LastTradedPrice": touchline.get("LTP", 0),
                "BidInfo": {"Price": bid_data.get("price", 0), "Size": bid_data.get("quantity", 0)} if bid_data else None,
                "AskInfo": {"Price": ask_data.get("price", 0), "Size": ask_data.get("quantity", 0)} if ask_data else None,
                "TotalTradedQuantity": touchline.get("totalTradedQuantity", 0),
                "ExchangeTimeStamp": touchline.get("exchangeTimestamp", 0),
                "ExchangeSegment": touchline.get("exchangeSegment", 2)
            }

            self.on_tick(tick_data)

        except Exception as e:
            if self.logger:
                self.logger.error(f"Touchline processing error: {e}")

    @property
    def is_connected(self) -> bool:
        return self._connected
