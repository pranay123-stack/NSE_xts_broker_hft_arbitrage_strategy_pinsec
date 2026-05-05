"""
================================================================================
DATABASE SCHEMA MODULE - XTS HFT SYSTEM
================================================================================

TimescaleDB schema definitions for the HFT trading system.

STRUCTURE:
    schema/
    ├── __init__.py              # Schema initialization utilities
    ├── tables/                  # Table definitions
    │   ├── 001_positions.sql    # Positions table
    │   ├── 002_orders.sql       # Orders table
    │   └── 003_signals.sql      # Signals table
    ├── indexes/                 # Index definitions
    │   ├── 001_positions_indexes.sql
    │   ├── 002_orders_indexes.sql
    │   └── 003_signals_indexes.sql
    ├── views/                   # Materialized views
    │   └── 001_daily_pnl_summary.sql
    └── functions/               # Utility functions
        └── 001_utility_functions.sql

USAGE:
    from src.shared.database.schema import initialize_schema

    # Initialize all tables, indexes, views
    initialize_schema(connection_pool)

================================================================================
"""

import os
from pathlib import Path
from typing import Optional

__version__ = "1.0.0"

# Schema directory path
SCHEMA_DIR = Path(__file__).parent


def get_sql_files(subdirectory: str) -> list:
    """
    Get sorted list of SQL files from a schema subdirectory

    Args:
        subdirectory: 'tables', 'indexes', 'views', or 'functions'

    Returns:
        Sorted list of Path objects to SQL files
    """
    subdir_path = SCHEMA_DIR / subdirectory
    if not subdir_path.exists():
        return []

    sql_files = sorted(subdir_path.glob("*.sql"))
    return sql_files


def read_sql_file(file_path: Path) -> str:
    """Read SQL file contents"""
    with open(file_path, 'r') as f:
        return f.read()


def execute_sql_file(connection, file_path: Path, logger=None) -> bool:
    """
    Execute a single SQL file

    Args:
        connection: Database connection
        file_path: Path to SQL file
        logger: Optional logger

    Returns:
        True if successful
    """
    try:
        sql = read_sql_file(file_path)

        with connection.cursor() as cur:
            cur.execute(sql)
            connection.commit()

        if logger:
            logger.info(f"Executed: {file_path.name}")
        return True

    except Exception as e:
        connection.rollback()
        if logger:
            logger.error(f"Failed to execute {file_path.name}: {e}")
        return False


def initialize_schema(pool, logger=None) -> bool:
    """
    Initialize complete database schema

    Executes SQL files in order:
    1. Tables
    2. Indexes
    3. Views
    4. Functions

    Args:
        pool: ConnectionPool instance
        logger: Optional logger

    Returns:
        True if all files executed successfully
    """
    execution_order = ['tables', 'indexes', 'views', 'functions']
    all_success = True

    with pool.get_connection() as conn:
        for subdirectory in execution_order:
            sql_files = get_sql_files(subdirectory)

            if logger:
                logger.info(f"Initializing {subdirectory}: {len(sql_files)} files")

            for sql_file in sql_files:
                success = execute_sql_file(conn, sql_file, logger)
                if not success:
                    all_success = False

    return all_success


def get_schema_version() -> str:
    """Get schema version"""
    return __version__


__all__ = [
    'SCHEMA_DIR',
    'get_sql_files',
    'read_sql_file',
    'execute_sql_file',
    'initialize_schema',
    'get_schema_version',
]
