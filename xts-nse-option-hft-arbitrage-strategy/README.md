# XTS HFT System v4

High-Frequency Trading System for NSE Options Arbitrage

## Overview

A production-grade, tick-by-tick Order Management System (OMS) for executing Put-Call Parity arbitrage on NSE Futures & Options. The system supports multi-leg order execution with sub-second latency.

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

## Features

- **Tick-by-tick market data** ingestion via XTS WebSocket
- **Multi-leg order execution** (3-leg simultaneous for arbitrage)
- **Real-time risk management** with position/loss limits
- **Auto-recovery** from API failures and crashes
- **Local tick storage** (Parquet/Pickle/CSV) for backtesting
- **Comprehensive monitoring** with console dashboard
- **Kill switch** for emergency trading halt

## Prerequisites

- Python 3.10+
- Redis 6.0+
- PostgreSQL 13+ with TimescaleDB extension
- XTS Broker API credentials

## Installation

```bash
# Clone repository
cd xts-hft-system_v4

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
# venv\Scripts\activate   # Windows

# Install dependencies
pip install -r requirements.txt

# Install pyarrow for tick storage (optional but recommended)
pip install pyarrow

# Setup database
./scripts/setup_timescaledb.sh
```

## Configuration

All configuration is in `config_files/`:

| File | Purpose |
|------|---------|
| `master.yaml` | Lists all config files to load |
| `xts_api.yaml` | XTS broker API credentials |
| `redis.yaml` | Redis connection settings |
| `timescaledb.yaml` | Database connection |
| `strategy.yaml` | Arbitrage entry/exit thresholds |
| `rms.yaml` | Risk limits (position, P&L, order size) |
| `execution.yaml` | Order execution settings |
| `market_data.yaml` | Market data & tick storage |

### Quick Config Setup

1. Update XTS credentials in `config_files/xts_api.yaml`:
```yaml
market_data:
  API_KEY: "your_api_key"
  API_SECRET: "your_api_secret"

interactive:
  API_KEY: "your_api_key"
  API_SECRET: "your_api_secret"
```

2. Set trading mode in `config_files/trading_mode.yaml`:
```yaml
mode: "PAPER"  # or "LIVE"
```

## Quick Start

```bash
# Start all processes
./scripts/start_system.sh

# Or start individually
./scripts/run_market_data.sh
./scripts/run_strategy.sh
./scripts/run_oms.sh
./scripts/run_risk_monitor.sh
./scripts/start_position_manager.sh

# Monitor system
./scripts/monitor_system.sh

# Stop all processes
./scripts/stop_system.sh
```

## Project Structure

```
xts-hft-system_v4/
├── config_files/          # YAML configuration (17 files)
├── scripts/               # Shell scripts for operations (21 files)
├── src/
│   ├── processes/         # 6 independent processes
│   │   ├── market_data/   # Market data ingestion
│   │   ├── strategy/      # Arbitrage signal generation
│   │   ├── oms/           # Order management
│   │   ├── rms/           # Risk management
│   │   ├── execution/     # Order execution
│   │   └── position_manager/  # Position tracking
│   └── shared/            # Shared modules
│       ├── config/        # Configuration loading
│       ├── redis/         # Redis client & streams
│       ├── database/      # TimescaleDB integration
│       ├── logging/       # HFT-optimized logging
│       ├── monitoring/    # Health checks & alerts
│       └── error_management/  # Exception handling
├── data/                  # Tick data storage (Parquet)
├── logs/                  # Process logs (by date)
└── docs/                  # Documentation
```

## Data Flow

1. **Market Data**: XTS WebSocket → Redis Stream (`xts:ticks`) → Local Files
2. **Strategy**: Consumes ticks → Detects arbitrage → Publishes signals
3. **OMS**: Receives signals → Sends to RMS → Routes to Execution
4. **RMS**: Validates position/loss limits → Approves/Rejects
5. **Execution**: Places orders via XTS API → Receives fills
6. **Position Manager**: Aggregates fills → Calculates P&L

## Arbitrage Strategy

Put-Call Parity: `C - P = F - K`

```
If (F-K) - (C-P) > threshold → Futures overpriced (Sell Fut, Buy Synthetic)
If (C-P) - (F-K) > threshold → Synthetic overpriced (Buy Fut, Sell Synthetic)
```

**3-Leg Execution:**
- Leg 1: Buy/Sell Call Option
- Leg 2: Sell/Buy Put Option
- Leg 3: Sell/Buy Futures

All 3 legs executed simultaneously via `ParallelExecutor`.

## Risk Management

Configurable limits in `config_files/rms.yaml`:

| Limit | Default |
|-------|---------|
| Max position per instrument | 900 lots |
| Max concurrent positions | 10 |
| Max daily loss | 25,000 INR |
| Max loss per trade | 2,000 INR |
| Circuit breaker | 5 consecutive losses |
| Kill switch | 100,000 INR loss |

## Tick Data Storage

Ticks are stored locally for backtesting:

- **Format**: Parquet (recommended), Pickle, or CSV
- **Location**: `data/ticks/YYYY-MM-DD/ticks_<instrument_id>.parquet`
- **Compression**: Snappy (default) or Gzip
- **Retention**: 30 days (configurable)

Configure in `config_files/market_data.yaml`:
```yaml
tick_storage:
  enable_storage: true
  format: "parquet"
  compression: "snappy"
  batch_size: 1000
```

## Monitoring

```bash
# Real-time dashboard
./scripts/monitor_system.sh

# View logs
tail -f logs/$(date +%Y-%m-%d)/oms.log
tail -f logs/$(date +%Y-%m-%d)/strategy.log
```

## Recovery

**Kill Switch Reset:**
```bash
redis-cli DEL rms:kill_switch
```

**Full System Reset:**
```bash
./scripts/reset_all.sh
```

## Scripts Reference

| Script | Description |
|--------|-------------|
| `start_system.sh` | Start all processes in order |
| `stop_system.sh` | Graceful shutdown |
| `reset_all.sh` | Full reset (Redis + DB) |
| `monitor_system.sh` | Real-time dashboard |
| `setup_timescaledb.sh` | Initialize database |
| `recovery_cli.sh` | Manual recovery tool |

## Technology Stack

- **Language**: Python 3.10+
- **Message Queue**: Redis 6.0+ (Streams)
- **Database**: PostgreSQL 13+ (TimescaleDB)
- **Broker API**: XTS Interactive API
- **Data Format**: Parquet (PyArrow)

## Performance

- **Tick processing**: < 100ms
- **Signal-to-order**: < 100ms
- **Multi-leg execution**: Parallel (< 200ms)
- **Batch tick storage**: 1000 ticks or 5 seconds

## License

Proprietary - Internal use only

## Support

For issues and feature requests, contact the development team.
