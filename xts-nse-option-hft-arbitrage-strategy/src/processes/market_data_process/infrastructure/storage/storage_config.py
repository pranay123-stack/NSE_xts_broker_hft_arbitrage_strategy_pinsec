"""
Storage Configuration
=====================

Configuration dataclass for tick data storage settings.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal


@dataclass
class StorageConfig:
    """Configuration for tick data storage."""

    # Storage paths
    base_path: Path = field(default_factory=lambda: Path("data/ticks"))

    # File format: parquet, pickle, or csv
    format: Literal["parquet", "pickle", "csv"] = "parquet"

    # Compression: snappy (fast), gzip (smaller), or none
    compression: Literal["snappy", "gzip", "none"] = "snappy"

    # Batching settings
    batch_size: int = 1000  # Write after N ticks
    flush_interval_seconds: float = 5.0  # Write after N seconds even if batch not full

    # File organization
    partition_by_instrument: bool = True  # Separate file per instrument
    partition_by_date: bool = True  # Daily folders

    # Retention (0 = keep forever)
    retention_days: int = 30

    # Performance
    enable_storage: bool = True  # Master switch
    async_writes: bool = True  # Non-blocking writes

    @classmethod
    def from_dict(cls, data: dict) -> "StorageConfig":
        """Create config from dictionary."""
        config = cls()

        if "base_path" in data:
            config.base_path = Path(data["base_path"])
        if "format" in data:
            config.format = data["format"]
        if "compression" in data:
            config.compression = data["compression"]
        if "batch_size" in data:
            config.batch_size = int(data["batch_size"])
        if "flush_interval_seconds" in data:
            config.flush_interval_seconds = float(data["flush_interval_seconds"])
        if "partition_by_instrument" in data:
            config.partition_by_instrument = bool(data["partition_by_instrument"])
        if "partition_by_date" in data:
            config.partition_by_date = bool(data["partition_by_date"])
        if "retention_days" in data:
            config.retention_days = int(data["retention_days"])
        if "enable_storage" in data:
            config.enable_storage = bool(data["enable_storage"])
        if "async_writes" in data:
            config.async_writes = bool(data["async_writes"])

        return config

    def to_dict(self) -> dict:
        """Convert config to dictionary."""
        return {
            "base_path": str(self.base_path),
            "format": self.format,
            "compression": self.compression,
            "batch_size": self.batch_size,
            "flush_interval_seconds": self.flush_interval_seconds,
            "partition_by_instrument": self.partition_by_instrument,
            "partition_by_date": self.partition_by_date,
            "retention_days": self.retention_days,
            "enable_storage": self.enable_storage,
            "async_writes": self.async_writes,
        }
