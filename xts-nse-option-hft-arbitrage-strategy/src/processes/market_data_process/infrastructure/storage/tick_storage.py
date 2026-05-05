"""
Tick Storage Service
====================

Stores tick data to local files in parquet, pickle, or CSV format.
Supports batching, compression, and daily rotation.

Features:
- Batch writes for performance
- Automatic daily file rotation
- Optional instrument partitioning
- Compression (snappy/gzip)
- Async writes to avoid blocking
- Automatic cleanup of old files
"""

import pickle
import threading
import time
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor

from .storage_config import StorageConfig


class TickStorageService:
    """
    Service for storing tick data to local files.

    Usage:
        storage = TickStorageService(config=config, logger=logger)
        storage.store_tick(tick_dict)
        storage.flush()
        storage.close()
    """

    def __init__(self, config: StorageConfig, logger=None):
        self.config = config
        self.logger = logger

        # Buffers: instrument_id -> list of ticks
        self._buffers: Dict[int, List[Dict]] = defaultdict(list)
        self._buffer_lock = threading.Lock()

        # Last flush time for time-based flushing
        self._last_flush_time = time.time()

        # Thread pool for async writes
        self._executor: Optional[ThreadPoolExecutor] = None
        if config.async_writes:
            self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="tick_storage")

        # Statistics
        self._stats = {
            "ticks_received": 0,
            "ticks_written": 0,
            "files_created": 0,
            "write_errors": 0,
            "last_write_time": None,
        }

        # Running flag
        self._running = True

        # Start flush timer thread
        self._flush_thread = threading.Thread(target=self._flush_timer_loop, daemon=True)
        self._flush_thread.start()

        # Ensure base directory exists
        if config.enable_storage:
            self._ensure_directory(config.base_path)

        if self.logger:
            self.logger.info(f"[TickStorage] Initialized - format={config.format}, path={config.base_path}")

    def store_tick(self, tick: Dict[str, Any]) -> None:
        """
        Store a tick. Buffered for batch writing.

        Args:
            tick: Tick data dictionary with keys:
                  instrument_id, ltp, bid, ask, bid_qty, ask_qty, volume, timestamp, exchange
        """
        if not self.config.enable_storage:
            return

        instrument_id = tick.get("instrument_id", 0)

        with self._buffer_lock:
            self._buffers[instrument_id].append(tick)
            self._stats["ticks_received"] += 1

            # Check if batch is full
            if len(self._buffers[instrument_id]) >= self.config.batch_size:
                self._flush_instrument(instrument_id)

    def flush(self) -> None:
        """Force flush all buffered ticks to files."""
        if not self.config.enable_storage:
            return

        with self._buffer_lock:
            for instrument_id in list(self._buffers.keys()):
                if self._buffers[instrument_id]:
                    self._flush_instrument(instrument_id)

        self._last_flush_time = time.time()

    def _flush_instrument(self, instrument_id: int) -> None:
        """Flush ticks for a specific instrument. Must hold _buffer_lock."""
        ticks = self._buffers[instrument_id]
        if not ticks:
            return

        # Clear buffer
        self._buffers[instrument_id] = []

        # Write async or sync
        if self._executor and self.config.async_writes:
            self._executor.submit(self._write_ticks, instrument_id, ticks)
        else:
            self._write_ticks(instrument_id, ticks)

    def _write_ticks(self, instrument_id: int, ticks: List[Dict]) -> None:
        """Write ticks to file. Thread-safe."""
        try:
            # Determine file path
            file_path = self._get_file_path(instrument_id)

            # Ensure directory exists
            self._ensure_directory(file_path.parent)

            # Write based on format
            if self.config.format == "parquet":
                self._write_parquet(file_path, ticks)
            elif self.config.format == "pickle":
                self._write_pickle(file_path, ticks)
            elif self.config.format == "csv":
                self._write_csv(file_path, ticks)

            self._stats["ticks_written"] += len(ticks)
            self._stats["last_write_time"] = datetime.now().isoformat()

            if self.logger:
                self.logger.debug(f"[TickStorage] Wrote {len(ticks)} ticks to {file_path}")

        except Exception as e:
            self._stats["write_errors"] += 1
            if self.logger:
                self.logger.error(f"[TickStorage] Write error: {e}")

    def _write_parquet(self, file_path: Path, ticks: List[Dict]) -> None:
        """Write ticks to parquet file."""
        try:
            import pyarrow as pa
            import pyarrow.parquet as pq
        except ImportError:
            if self.logger:
                self.logger.warning("[TickStorage] pyarrow not installed, falling back to pickle")
            self._write_pickle(file_path.with_suffix(".pkl"), ticks)
            return

        # Convert to PyArrow table
        table = pa.Table.from_pylist(ticks)

        # Compression mapping
        compression_map = {
            "snappy": "snappy",
            "gzip": "gzip",
            "none": None,
        }
        compression = compression_map.get(self.config.compression)

        # Append or create
        file_path = file_path.with_suffix(".parquet")
        if file_path.exists():
            # Read existing and append
            existing_table = pq.read_table(file_path)
            table = pa.concat_tables([existing_table, table])

        pq.write_table(table, file_path, compression=compression)

        if not file_path.exists():
            self._stats["files_created"] += 1

    def _write_pickle(self, file_path: Path, ticks: List[Dict]) -> None:
        """Write ticks to pickle file."""
        file_path = file_path.with_suffix(".pkl")

        existing_ticks = []
        if file_path.exists():
            with open(file_path, "rb") as f:
                existing_ticks = pickle.load(f)

        all_ticks = existing_ticks + ticks

        with open(file_path, "wb") as f:
            pickle.dump(all_ticks, f, protocol=pickle.HIGHEST_PROTOCOL)

        if not existing_ticks:
            self._stats["files_created"] += 1

    def _write_csv(self, file_path: Path, ticks: List[Dict]) -> None:
        """Write ticks to CSV file."""
        import csv

        file_path = file_path.with_suffix(".csv")
        file_exists = file_path.exists()

        mode = "a" if file_exists else "w"
        with open(file_path, mode, newline="") as f:
            if ticks:
                writer = csv.DictWriter(f, fieldnames=ticks[0].keys())
                if not file_exists:
                    writer.writeheader()
                    self._stats["files_created"] += 1
                writer.writerows(ticks)

    def _get_file_path(self, instrument_id: int) -> Path:
        """Generate file path based on configuration."""
        path = self.config.base_path

        # Add date partition
        if self.config.partition_by_date:
            date_str = datetime.now().strftime("%Y-%m-%d")
            path = path / date_str

        # Add instrument partition or use combined file
        if self.config.partition_by_instrument:
            filename = f"ticks_{instrument_id}"
        else:
            filename = "ticks_all"

        return path / filename

    def _ensure_directory(self, path: Path) -> None:
        """Create directory if it doesn't exist."""
        path.mkdir(parents=True, exist_ok=True)

    def _flush_timer_loop(self) -> None:
        """Background thread for time-based flushing."""
        while self._running:
            time.sleep(1.0)  # Check every second

            if not self.config.enable_storage:
                continue

            elapsed = time.time() - self._last_flush_time
            if elapsed >= self.config.flush_interval_seconds:
                self.flush()

    def cleanup_old_files(self) -> int:
        """
        Delete files older than retention_days.

        Returns:
            Number of files deleted.
        """
        if self.config.retention_days <= 0:
            return 0

        deleted = 0
        cutoff_date = datetime.now() - timedelta(days=self.config.retention_days)

        try:
            for date_folder in self.config.base_path.iterdir():
                if not date_folder.is_dir():
                    continue

                try:
                    folder_date = datetime.strptime(date_folder.name, "%Y-%m-%d")
                    if folder_date < cutoff_date:
                        # Delete all files in folder
                        for file in date_folder.iterdir():
                            file.unlink()
                            deleted += 1
                        date_folder.rmdir()

                        if self.logger:
                            self.logger.info(f"[TickStorage] Cleaned up old folder: {date_folder}")

                except ValueError:
                    # Not a date folder, skip
                    continue

        except Exception as e:
            if self.logger:
                self.logger.error(f"[TickStorage] Cleanup error: {e}")

        return deleted

    def get_stats(self) -> Dict[str, Any]:
        """Get storage statistics."""
        return {
            **self._stats,
            "buffer_sizes": {k: len(v) for k, v in self._buffers.items()},
            "enabled": self.config.enable_storage,
            "format": self.config.format,
        }

    def close(self) -> None:
        """Graceful shutdown - flush all pending and stop threads."""
        self._running = False

        # Final flush
        self.flush()

        # Shutdown executor
        if self._executor:
            self._executor.shutdown(wait=True)

        if self.logger:
            stats = self.get_stats()
            self.logger.info(
                f"[TickStorage] Closed - received={stats['ticks_received']}, "
                f"written={stats['ticks_written']}, errors={stats['write_errors']}"
            )
