#!/usr/bin/env python3
"""End of Day Maintenance Script - Flush Redis streams and cache."""

import sys
import argparse
from datetime import datetime
from pathlib import Path

# Add project root to path dynamically
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.shared.redis import HFTClient
from src.shared.logging import get_logger


# All streams used in the system
STREAMS = [
    "xts:ticks",
    "xts:signals",
    "xts:risk_requests",
    "xts:risk_responses",
    "xts:execution_requests",
    "xts:execution_responses",
    "xts:position_updates",
    "xts:strategy_updates",
    "xts:dlq",
]

# Consumer groups
CONSUMER_GROUPS = {
    "xts:ticks": ["strategy_group"],
    "xts:signals": ["oms_group"],
    "xts:risk_requests": ["rms_group"],
    "xts:risk_responses": ["oms_group"],
    "xts:execution_requests": ["execution_group"],
    "xts:execution_responses": ["oms_group"],
    "xts:position_updates": ["position_manager_group"],
    "xts:strategy_updates": ["strategy_group"],
}


def run_eod_maintenance(
    flush_streams: bool = True,
    flush_cache: bool = True,
    flush_state: bool = False,
    trim_only: bool = False,
    max_stream_len: int = 1000,
    logger=None
):
    """Run end of day maintenance.

    Args:
        flush_streams: Flush all streams
        flush_cache: Flush tick cache
        flush_state: Flush all state (positions, orders) - DANGEROUS
        trim_only: Only trim streams, don't delete
        max_stream_len: Max length when trimming
        logger: Logger instance
    """
    logger = logger or get_logger("eod_maintenance")

    logger.info("=" * 60)
    logger.info("END OF DAY MAINTENANCE")
    logger.info(f"Started at: {datetime.now().isoformat()}")
    logger.info("=" * 60)

    # Connect to Redis
    client = HFTClient(
        process_name="eod_maintenance",
        logger=logger
    )

    results = {
        "streams": {},
        "cache": 0,
        "state": {},
        "consumers": {},
    }

    # 1. Handle streams
    if flush_streams or trim_only:
        logger.info("\n--- STREAM CLEANUP ---")

        for stream in STREAMS:
            info = client.get_stream_info(stream)
            logger.info(f"Stream: {stream} - {info.get('length', 0)} entries")

            if trim_only:
                removed = client.trim_stream(stream, max_stream_len)
                results["streams"][stream] = {"trimmed": removed}
            elif flush_streams:
                removed = client.flush_stream(stream)
                results["streams"][stream] = {"flushed": removed}

    # 2. Cleanup idle consumers
    logger.info("\n--- CONSUMER CLEANUP ---")
    for stream, groups in CONSUMER_GROUPS.items():
        for group in groups:
            removed = client.cleanup_idle_consumers(stream, group)
            if removed:
                results["consumers"][f"{stream}:{group}"] = removed

    # 3. Flush tick cache
    if flush_cache:
        logger.info("\n--- CACHE CLEANUP ---")
        results["cache"] = client.flush_tick_cache()
        logger.info(f"Flushed {results['cache']} cached ticks")

    # 4. Flush state (DANGEROUS - only on explicit request)
    if flush_state:
        logger.info("\n--- STATE CLEANUP (DANGEROUS) ---")
        logger.warning("Flushing all state - this will clear positions, orders, etc!")
        results["state"] = client.flush_all_state()

    # Summary
    logger.info("\n--- SUMMARY ---")
    logger.info(f"Streams processed: {len(results['streams'])}")
    logger.info(f"Cached ticks flushed: {results['cache']}")
    if results['state']:
        logger.info(f"State flushed: {results['state']}")

    logger.info(f"\nCompleted at: {datetime.now().isoformat()}")
    logger.info("=" * 60)

    client.graceful_shutdown()

    return results


def main():
    parser = argparse.ArgumentParser(description="End of Day Redis Maintenance")

    parser.add_argument(
        "--trim-only",
        action="store_true",
        help="Only trim streams (don't delete)"
    )
    parser.add_argument(
        "--max-len",
        type=int,
        default=1000,
        help="Max stream length when trimming (default: 1000)"
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Don't flush tick cache"
    )
    parser.add_argument(
        "--flush-state",
        action="store_true",
        help="Flush all state (DANGEROUS - clears positions/orders)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be done without doing it"
    )

    args = parser.parse_args()

    logger = get_logger("eod_maintenance")

    if args.dry_run:
        logger.info("DRY RUN - showing current state only")

        client = HFTClient(process_name="eod_check", logger=logger)

        for stream in STREAMS:
            info = client.get_stream_info(stream)
            logger.info(f"{stream}: {info.get('length', 0)} entries")

        client.graceful_shutdown()
        return

    # Confirm if flushing state
    if args.flush_state:
        confirm = input("WARNING: This will flush all positions and orders! Type 'YES' to confirm: ")
        if confirm != "YES":
            logger.info("Aborted")
            return

    run_eod_maintenance(
        flush_streams=not args.trim_only,
        flush_cache=not args.no_cache,
        flush_state=args.flush_state,
        trim_only=args.trim_only,
        max_stream_len=args.max_len,
        logger=logger
    )


if __name__ == "__main__":
    main()
