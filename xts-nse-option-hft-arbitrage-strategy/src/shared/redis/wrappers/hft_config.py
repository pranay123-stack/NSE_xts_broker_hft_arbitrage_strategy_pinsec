"""
HFT Redis Configuration - Optimized for low latency
====================================================

Key settings for HFT multi-leg execution:
- Lower block timeouts (1-5ms vs 100ms)
- Smaller batch sizes for faster processing
- Aggressive stream trimming
- Dedicated connection pools
- TCP_NODELAY to disable Nagle's algorithm
- Optimized socket buffers
"""

import socket
from dataclasses import dataclass, field
from typing import Optional, Dict, Any


@dataclass
class HFTStreamConfig:
    """Optimized stream config for HFT."""

    # Stream settings
    max_length: int = 1000           # Keep streams small (vs 10000 default)
    block_ms: int = 1                # Ultra-low block (vs 100ms default)
    batch_size: int = 1              # Process 1 at a time for lowest latency

    # Crash recovery
    idle_threshold_ms: int = 5000    # 5s for XCLAIM (vs 30s default)
    max_retries: int = 1             # Fail fast

    # Multi-leg specific
    multileg_max_length: int = 500   # Smaller for multi-leg streams
    multileg_block_ms: int = 1       # 1ms block for multi-leg


@dataclass
class HFTConnectionConfig:
    """Optimized connection config for HFT."""

    host: str = "localhost"
    port: int = 6379
    db: int = 0
    password: Optional[str] = None

    # Socket settings - aggressive timeouts
    socket_timeout: float = 1.0       # 1s timeout (vs 5s default)
    socket_connect_timeout: float = 1.0
    socket_keepalive: bool = True     # Keep connections alive
    socket_keepalive_options: dict = None

    # Connection pool - larger for HFT
    max_connections: int = 50         # More connections (vs 10 default)
    retry_on_timeout: bool = False    # Don't retry - fail fast

    # Response handling
    decode_responses: bool = True

    # HFT Socket Optimizations
    tcp_nodelay: bool = True          # Disable Nagle's algorithm (critical for HFT)
    socket_buffer_size: int = 262144  # 256KB send/receive buffers

    def __post_init__(self):
        # TCP keepalive options for Linux
        if self.socket_keepalive_options is None:
            self.socket_keepalive_options = {
                # TCP_KEEPIDLE: Start keepalive after 1 second
                1: 1,
                # TCP_KEEPINTVL: Interval between probes
                2: 1,
                # TCP_KEEPCNT: Number of probes before failure
                3: 3,
            }

    def get_socket_options(self) -> Dict[int, Any]:
        """Get socket options for connection pool."""
        options = {}
        if self.tcp_nodelay:
            # Disable Nagle's algorithm - critical for HFT
            # Prevents TCP buffering delays (40-200ms savings)
            options[socket.TCP_NODELAY] = 1
        if self.socket_buffer_size:
            # Larger buffers for burst traffic
            options[socket.SO_SNDBUF] = self.socket_buffer_size
            options[socket.SO_RCVBUF] = self.socket_buffer_size
        return options


@dataclass
class HFTConfig:
    """Combined HFT configuration."""

    # Connection
    connection: HFTConnectionConfig = None

    # Streams
    stream: HFTStreamConfig = None

    # Latency thresholds (microseconds)
    warn_latency_us: int = 1000      # Warn if > 1ms
    error_latency_us: int = 5000     # Error if > 5ms

    # Message expiry
    signal_expiry_ms: int = 1000     # Signals expire after 1s (vs 5s default)
    tick_expiry_ms: int = 500        # Ticks expire after 500ms

    def __post_init__(self):
        if self.connection is None:
            self.connection = HFTConnectionConfig()
        if self.stream is None:
            self.stream = HFTStreamConfig()


# Pre-configured HFT configs
HFT_ULTRALOW_LATENCY = HFTConfig(
    connection=HFTConnectionConfig(
        socket_timeout=0.5,
        socket_connect_timeout=0.5,
        max_connections=100,
        retry_on_timeout=False,
    ),
    stream=HFTStreamConfig(
        max_length=500,
        block_ms=0,  # Non-blocking
        batch_size=1,
        idle_threshold_ms=1000,
    ),
    warn_latency_us=500,
    error_latency_us=2000,
    signal_expiry_ms=500,
)

HFT_BALANCED = HFTConfig(
    connection=HFTConnectionConfig(
        socket_timeout=1.0,
        max_connections=50,
    ),
    stream=HFTStreamConfig(
        max_length=1000,
        block_ms=1,
        batch_size=1,
    ),
    signal_expiry_ms=1000,
)

HFT_RELIABLE = HFTConfig(
    connection=HFTConnectionConfig(
        socket_timeout=2.0,
        max_connections=30,
        retry_on_timeout=True,
    ),
    stream=HFTStreamConfig(
        max_length=2000,
        block_ms=5,
        batch_size=5,
    ),
    signal_expiry_ms=2000,
)
