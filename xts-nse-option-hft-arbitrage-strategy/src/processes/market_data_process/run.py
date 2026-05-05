"""Run - Single responsibility: Entry point and signal handlers."""

import signal
import sys
from src.shared.logging import get_logger
from .handler import MarketDataHandler


def main():
    """Entry point for Market Data process."""
    logger = get_logger("market_data")
    handler = MarketDataHandler(logger)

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
        logger.error(f"Market Data failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
