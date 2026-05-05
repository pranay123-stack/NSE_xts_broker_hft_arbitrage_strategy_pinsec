"""
Tick Data Storage Module
========================

Provides local file storage for tick data in parquet format.
Supports daily rotation, compression, and batch writes.

Usage:
    from src.processes.market_data_process.infrastructure.storage import TickStorageService

    storage = TickStorageService(config=storage_config, logger=logger)
    storage.store_tick(tick)
    storage.flush()  # Force write pending ticks
    storage.close()  # Graceful shutdown
"""

from .tick_storage import TickStorageService
from .storage_config import StorageConfig

__all__ = [
    'TickStorageService',
    'StorageConfig',
]
