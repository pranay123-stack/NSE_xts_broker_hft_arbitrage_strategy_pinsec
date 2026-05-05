"""Run - Single responsibility: Entry point and signal handlers."""

import signal
import sys
from src.shared.logging import get_logger
from .handler import PositionManagerHandler


def main():
    """Entry point for Position Manager process."""
    logger = get_logger("position_manager")
    handler = PositionManagerHandler(logger)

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
        logger.error(f"Position Manager failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
