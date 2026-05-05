"""
================================================================================
DATABASE MODULE - XTS HFT SYSTEM
================================================================================

TimescaleDB persistence layer for trading data.

STRUCTURE:
    database/
    ├── __init__.py              # Main exports
    ├── connection.py            # Connection pool manager
    ├── base.py                  # Base repository class
    ├── trading_data_manager.py  # Main facade
    ├── config/                  # Database configuration
    │   └── database_config.py
    ├── domain/                  # Pure domain models (NO I/O)
    │   ├── models/
    │   │   ├── persisted_position.py
    │   │   ├── persisted_order.py
    │   │   ├── persisted_signal.py
    │   │   └── pnl_summary.py
    │   └── validation/
    │       └── persistence_validator.py
    ├── repositories/            # Data access layer
    │   ├── position_repository.py
    │   ├── order_repository.py
    │   ├── signal_repository.py
    │   └── pnl_repository.py
    └── schema/                  # SQL schema files
        ├── tables/
        ├── indexes/
        ├── views/
        └── functions/

USAGE:
    from src.shared.database import TradingDataManager

    # Initialize from config (reads from environment)
    manager = TradingDataManager.from_config(logger)

    # Save position
    manager.save_position({
        'signal_id': 'SIG-001',
        'strategy': 'ARB1',
        'strike': 20000,
        'entry_spread': 5.0,
        'entry_prices': {'call': 100, 'put': 95, 'fut': 24500},
        'lot_size': 1
    })

    # Close position
    manager.close_position('SIG-001', {
        'exit_spread': 3.0,
        'exit_prices': {'call': 98, 'put': 93, 'fut': 24502},
        'realized_pnl': 2.0,
        'exit_reason': 'TARGET'
    })

    # Get P&L
    pnl = manager.get_daily_pnl(strategy='ARB1')
    print(f"Today's P&L: {pnl['total_pnl']}")

ENVIRONMENT VARIABLES:
    TIMESCALE_HOST          - Database host (default: localhost)
    TIMESCALE_PORT          - Database port (default: 5432)
    TIMESCALE_DATABASE      - Database name (default: trading_state)
    TIMESCALE_USER          - Database user (default: trading_user)
    TIMESCALE_PASSWORD      - Database password
    TIMESCALE_MIN_CONNECTIONS - Min pool size (default: 2)
    TIMESCALE_MAX_CONNECTIONS - Max pool size (default: 10)
================================================================================
"""

__version__ = "3.0.0"

# ============================================================================
# MAIN FACADE
# ============================================================================

from .trading_data_manager import TradingDataManager

# ============================================================================
# CONNECTION MANAGEMENT
# ============================================================================

from .connection import (
    ConnectionPool,
    get_connection,
    execute_query,
)

# ============================================================================
# BASE CLASSES
# ============================================================================

from .base import BaseRepository

# ============================================================================
# CONFIGURATION
# ============================================================================

from .config import (
    DatabaseConfig,
    get_database_config,
)

# ============================================================================
# DOMAIN MODELS
# ============================================================================

from .domain.models import (
    PersistedPosition,
    PersistedOrder,
    PersistedSignal,
    PnLSummary,
)

# ============================================================================
# VALIDATION
# ============================================================================

from .domain.validation import PersistenceValidator

# ============================================================================
# REPOSITORIES
# ============================================================================

from .repositories import (
    PositionRepository,
    OrderRepository,
    SignalRepository,
    PnLRepository,
)

# ============================================================================
# SCHEMA
# ============================================================================

from .schema import initialize_schema

# ============================================================================
# PUBLIC API
# ============================================================================

__all__ = [
    # Main Facade
    'TradingDataManager',

    # Connection
    'ConnectionPool',
    'get_connection',
    'execute_query',

    # Base
    'BaseRepository',

    # Config
    'DatabaseConfig',
    'get_database_config',

    # Domain Models
    'PersistedPosition',
    'PersistedOrder',
    'PersistedSignal',
    'PnLSummary',

    # Validation
    'PersistenceValidator',

    # Repositories
    'PositionRepository',
    'OrderRepository',
    'SignalRepository',
    'PnLRepository',

    # Schema
    'initialize_schema',
]
