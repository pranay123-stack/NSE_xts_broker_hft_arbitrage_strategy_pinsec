"""Run - Single responsibility: Entry point and signal handlers."""

import signal
import sys
from src.shared.logging import get_logger
from .handler import StrategyHandler


def main():
    """Entry point for Strategy process."""
    logger = get_logger("strategy")
    handler = StrategyHandler(logger)

    # Signal handlers
    def shutdown(signum, frame):
        logger.info(f"Received signal {signum}")
        handler.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    # Start
    try:
        handler.start()
    except Exception as e:
        logger.error(f"Strategy failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
