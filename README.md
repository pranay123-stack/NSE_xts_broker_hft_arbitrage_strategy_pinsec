# NSE HFT Arbitrage Strategy - XTS Broker (Pinsec)

A production-grade **High-Frequency Trading (HFT)** system for executing **Put-Call Parity Arbitrage** on NSE Futures & Options using the **XTS Broker API**. Built as a multi-process, event-driven architecture with sub-second latency for real-time 3-leg simultaneous order execution.

---

## Overview

This system identifies and exploits pricing inefficiencies between NIFTY futures and synthetic futures (constructed from ATM Call and Put options) using the **Put-Call Parity** relationship:

```
C - P = F - K
```

When the deviation between the theoretical and actual prices exceeds a configurable threshold, the system executes a 3-leg arbitrage trade simultaneously.

| Signal | Condition | Action |
|--------|-----------|--------|
| **ARB1** | Futures overpriced: `(F-K) - (C-P) > threshold` | Sell Futures + Buy Call + Sell Put |
| **ARB2** | Synthetic overpriced: `(C-P) - (F-K) > threshold` | Buy Futures + Sell Call + Buy Put |

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        XTS BROKER API                            │
├─────────────────────────────────────────────────────────────────┤
│  Market Data WebSocket  │  Interactive Orders REST/WebSocket    │
└────────────┬────────────────────────────────────────┬───────────┘
             │                                        │
        ┌────▼─────────┐                         ┌───▼──────────┐
        │ Market Data  │                         │  Execution   │
        │   Process    │                         │   Process    │
        └────┬─────────┘                         └───▲──────────┘
             │ xts:ticks                             │
        ┌────▼─────────┐      xts:signals      ┌────┴──────────┐
        │  Strategy    │──────────────────────▶│     OMS       │
        │   Process    │◀──────────────────────│   Process     │
        └──────────────┘   xts:strategy_updates└───────┬───────┘
                                                       │
                              ┌─────────────────┬──────┴──────┐
                              │                 │             │
                         ┌────▼────┐      ┌─────▼─────┐ ┌─────▼─────┐
                         │   RMS   │      │ Position  │ │ Execution │
                         │ Process │      │  Manager  │ │  Process  │
                         └─────────┘      └───────────┘ └───────────┘
```

The system consists of **6 independent processes** communicating exclusively via **Redis Streams**, ensuring fault isolation and horizontal scalability.

---

## Key Features

- **Tick-by-tick market data** ingestion via XTS WebSocket with sub-100ms processing
- **3-leg simultaneous order execution** using parallel threading for arbitrage trades
- **Real-time risk management** with position limits, daily loss limits, and circuit breakers
- **Kill switch mechanism** for emergency trading halt with automatic triggers
- **Auto-recovery** from API failures, process crashes, and Redis disconnections
- **Local tick storage** in Parquet/Pickle/CSV format for backtesting
- **TimescaleDB persistence** for orders, positions, signals, and P&L tracking
- **Process supervisor** with heartbeat monitoring and auto-restart
- **Comprehensive logging** with HFT-optimized formatters and rotation
- **Paper trading mode** for strategy validation without live execution

---

## System Components

### 1. Market Data Process
- Connects to XTS WebSocket for real-time NIFTY F&O tick data
- Validates and publishes ticks to Redis stream (`xts:ticks`)
- Auto-reconnects on WebSocket failure
- Caches latest tick per instrument

### 2. Strategy Engine
- Consumes ticks and maintains in-memory price state
- Detects Put-Call Parity arbitrage opportunities
- Generates entry/exit signals with configurable thresholds
- Dynamically updates ATM strike as futures price moves

### 3. Order Management System (OMS)
- Manages full order lifecycle with state machine
- Supports multi-leg orders (3-leg arbitrage)
- Coordinates between RMS, Execution, and Position Manager
- Persists orders for crash recovery

### 4. Risk Management System (RMS)
- Sequential validation: order size → position limits → P&L limits
- Circuit breaker after consecutive losses
- Kill switch on critical loss threshold
- Aggregate risk checks for multi-leg orders

### 5. Execution Engine
- Places orders via XTS REST API
- Parallel execution of all 3 legs simultaneously (ThreadPool with 5 workers)
- Monitors fills via WebSocket
- HFT-optimized Redis client for minimal latency

### 6. Position Manager
- Aggregates positions by instrument
- Real-time P&L calculation (realized + unrealized)
- Persists snapshots to TimescaleDB
- Handles new trading day resets

---

## Risk Management

| Parameter | Default Value |
|-----------|--------------|
| Max position per instrument | 900 lots |
| Max concurrent positions | 10 |
| Max order size | 100 lots |
| Max daily loss | ₹25,000 |
| Max loss per trade | ₹2,000 |
| Daily loss warning | ₹15,000 |
| Circuit breaker | 5 consecutive losses |
| Kill switch threshold | ₹100,000 |

---

## Data Flow (Signal-to-Fill)

```
XTS WebSocket → Market Data → Redis (xts:ticks)
    → Strategy Engine → Redis (xts:signals)
    → OMS → Redis (xts:risk_requests)
    → RMS Validation → Redis (xts:risk_responses)
    → OMS → Redis (xts:execution_requests)
    → Execution (3 parallel threads) → XTS API
    → Fill Response → OMS → Position Manager → TimescaleDB
```

**Latency targets:**
- Tick processing: < 100ms
- Signal to order: < 100ms
- Multi-leg execution: < 200ms (parallel)

---

## Technology Stack

| Component | Technology |
|-----------|-----------|
| Language | Python 3.10+ |
| Message Queue | Redis 6.0+ (Streams, Pub/Sub, Hashes) |
| Database | PostgreSQL 13+ with TimescaleDB |
| Broker API | XTS Interactive API (REST + WebSocket) |
| Data Storage | Apache Parquet (PyArrow) |
| Process Management | Shell scripts with supervisor |

---

## Project Structure

```
├── docs/                              # Strategy documentation & specs
│   ├── Arbitrage_future_option_strategy_v1.py
│   ├── Arbitrage_future_option_strategy_v2.py
│   └── pinsec_xts_details.md
│
└── xts-nse-option-hft-arbitrage-strategy/   # Main system
    ├── config_files/                  # 14 YAML configuration files
    │   ├── master.yaml                # Config file registry
    │   ├── xts.yaml                   # XTS broker API credentials
    │   ├── redis.yaml                 # Redis connection & streams
    │   ├── strategy.yaml              # Arbitrage thresholds
    │   ├── rms.yaml                   # Risk limits
    │   ├── execution.yaml             # Order execution settings
    │   ├── market_data.yaml           # Tick storage settings
    │   ├── instrument.yaml            # NIFTY specifications
    │   ├── trading_mode.yaml          # PAPER/LIVE mode
    │   └── ...
    ├── scripts/                       # System management scripts
    │   ├── start_system.sh            # Start all processes
    │   ├── stop_system.sh             # Graceful shutdown
    │   ├── reset.sh                   # Full system reset
    │   ├── monitor.sh                 # Real-time dashboard
    │   └── setup_timescaledb.sh       # Database initialization
    ├── src/
    │   ├── processes/                 # 6 independent processes
    │   │   ├── market_data/           # Tick ingestion
    │   │   ├── strategy/              # Signal generation
    │   │   ├── oms/                   # Order management
    │   │   ├── rms/                   # Risk management
    │   │   ├── execution/             # Order execution
    │   │   └── position_manager/      # Position tracking
    │   └── shared/                    # Shared modules
    │       ├── config/                # YAML config loader
    │       ├── redis/                 # HFT-optimized Redis client
    │       ├── database/              # TimescaleDB integration
    │       ├── logging/               # HFT logging framework
    │       ├── monitoring/            # Health checks & alerts
    │       ├── error_management/      # Exception handling
    │       └── xts_api/               # XTS SDK integration
    ├── data/                          # Tick data storage (Parquet)
    └── logs/                          # Process logs (by date)
```

---

## Prerequisites

- Python 3.10+
- Redis 6.0+
- PostgreSQL 13+ with TimescaleDB extension
- XTS Broker API credentials (Pinsec/Symphony Fintech)

## Installation

```bash
# Clone repository
git clone https://github.com/pranay123-stack/NSE_xts_broker_hft_arbitrage_strategy_pinsec.git
cd NSE_xts_broker_hft_arbitrage_strategy_pinsec/xts-nse-option-hft-arbitrage-strategy

# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Note: Install specific socketio versions for XTS compatibility
pip install python-engineio==3.14.2 python-socketio==4.6.0

# Install pyarrow for tick storage
pip install pyarrow

# Setup database
./scripts/setup_timescaledb.sh
```

## Configuration

1. Update XTS credentials in `config_files/xts.yaml`
2. Set trading mode in `config_files/trading_mode.yaml` (`PAPER` or `LIVE`)
3. Configure risk limits in `config_files/rms.yaml`
4. Adjust strategy thresholds in `config_files/strategy.yaml`

## Quick Start

```bash
# Start all processes
./scripts/start_system.sh

# Monitor system
./scripts/monitor.sh

# Stop all processes
./scripts/stop_system.sh

# Full reset (Redis + DB)
./scripts/reset.sh
```

---

## Recovery & Kill Switch

**Kill Switch** is automatically triggered when:
- Daily loss exceeds ₹100,000
- Critical process crash (OMS/Execution/RMS)
- Manual activation

**Reset kill switch:**
```bash
redis-cli DEL rms:kill_switch
```

**Recovery scenarios** are handled automatically:
- Single process crash → Supervisor auto-restarts with state reload from DB
- Redis crash → Exponential backoff reconnection, state recovered from TimescaleDB
- Same-day restart → All processes reload state from database
- New trading day → P&L reset, positions carried forward

---

## Tick Data Storage

Ticks are stored locally for backtesting:
- **Format:** Parquet (recommended), Pickle, or CSV
- **Location:** `data/ticks/YYYY-MM-DD/ticks_<instrument_id>.parquet`
- **Compression:** Snappy (default)
- **Batch size:** 1000 ticks or 5 seconds

---

## References

- [XTS API Documentation](https://symphonyfintech.com/xtsapi/)
- [XTS Python Client SDK](https://github.com/symphonyfintech/xts-pythonclient-api-sdk)

---

## License

Proprietary - All rights reserved.
