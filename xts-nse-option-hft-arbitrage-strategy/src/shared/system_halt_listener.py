"""
System Halt Listener - Listen for critical crash notifications
==============================================================

Allows processes to subscribe to system halt notifications and
gracefully shutdown when a critical process crashes.

Usage:
    from src.shared.system_halt_listener import SystemHaltListener

    def on_halt(message):
        logger.critical(f"System halt: {message}")
        save_state()
        sys.exit(1)

    halt_listener = SystemHaltListener(
        redis_client=redis_client,
        on_halt_callback=on_halt,
        process_name="strategy"
    )
    halt_listener.start()
"""

import threading
import json
from typing import Callable, Optional, Dict
from datetime import datetime
import redis


# Redis keys (must match process_supervisor.py)
KILL_SWITCH_KEY = "rms:kill_switch"
SYSTEM_HALT_CHANNEL = "xts:system_halt"


class SystemHaltListener:
    """
    Listens for system halt notifications via Redis pub/sub.

    When a critical process (OMS/Execution/RMS) crashes, the supervisor
    publishes a SYSTEM_HALT message. This listener receives it and
    triggers the callback to allow graceful shutdown.
    """

    def __init__(
        self,
        redis_client: redis.Redis,
        on_halt_callback: Callable[[Dict], None],
        process_name: str = "unknown",
        logger=None
    ):
        """
        Args:
            redis_client: Redis connection
            on_halt_callback: Function to call when halt signal received
            process_name: Name of this process (for logging)
            logger: Optional logger instance
        """
        self._redis = redis_client
        self._on_halt = on_halt_callback
        self._process_name = process_name
        self._logger = logger
        self._running = False
        self._listener_thread: Optional[threading.Thread] = None
        self._pubsub: Optional[redis.client.PubSub] = None

    def start(self) -> None:
        """Start listening for halt signals in background thread."""
        if self._running:
            return

        self._running = True
        self._listener_thread = threading.Thread(
            target=self._listen_loop,
            daemon=True,
            name=f"halt_listener_{self._process_name}"
        )
        self._listener_thread.start()

        if self._logger:
            self._logger.info(f"[{self._process_name}] System halt listener started")

    def stop(self) -> None:
        """Stop listening for halt signals."""
        self._running = False
        if self._pubsub:
            try:
                self._pubsub.unsubscribe()
                self._pubsub.close()
            except Exception:
                pass
        self._pubsub = None

        if self._logger:
            self._logger.info(f"[{self._process_name}] System halt listener stopped")

    def check_kill_switch(self) -> bool:
        """Check if kill switch is currently active.

        Returns:
            True if kill switch is active, False otherwise
        """
        try:
            active = self._redis.hget(KILL_SWITCH_KEY, "active")
            return active == "true"
        except Exception:
            return False

    def get_kill_switch_info(self) -> Optional[Dict]:
        """Get details about the active kill switch.

        Returns:
            Dict with kill switch info or None if not active
        """
        try:
            if not self.check_kill_switch():
                return None
            return self._redis.hgetall(KILL_SWITCH_KEY)
        except Exception:
            return None

    def _listen_loop(self) -> None:
        """Background loop to listen for halt messages."""
        try:
            self._pubsub = self._redis.pubsub()
            self._pubsub.subscribe(SYSTEM_HALT_CHANNEL)

            if self._logger:
                self._logger.info(
                    f"[{self._process_name}] Subscribed to {SYSTEM_HALT_CHANNEL}"
                )

            while self._running:
                try:
                    message = self._pubsub.get_message(timeout=1.0)
                    if message and message["type"] == "message":
                        self._handle_halt_message(message["data"])
                except Exception as e:
                    if self._logger:
                        self._logger.error(
                            f"[{self._process_name}] Error in halt listener: {e}"
                        )

        except Exception as e:
            if self._logger:
                self._logger.error(
                    f"[{self._process_name}] Halt listener failed to start: {e}"
                )

    def _handle_halt_message(self, data: str) -> None:
        """Handle incoming halt message."""
        try:
            halt_info = json.loads(data)

            if self._logger:
                self._logger.critical(
                    f"[{self._process_name}] SYSTEM HALT RECEIVED - "
                    f"Crashed: {halt_info.get('crashed_process')}, "
                    f"Reason: {halt_info.get('reason')}"
                )

            # Call the halt callback
            if self._on_halt:
                self._on_halt(halt_info)

        except json.JSONDecodeError:
            if self._logger:
                self._logger.error(
                    f"[{self._process_name}] Invalid halt message: {data}"
                )
        except Exception as e:
            if self._logger:
                self._logger.error(
                    f"[{self._process_name}] Error handling halt: {e}"
                )


def create_halt_handler(
    process_name: str,
    save_state_fn: Optional[Callable] = None,
    cleanup_fn: Optional[Callable] = None,
    logger=None
) -> Callable[[Dict], None]:
    """
    Create a standard halt handler for processes.

    Args:
        process_name: Name of the process
        save_state_fn: Function to save process state before exit
        cleanup_fn: Function for any cleanup before exit
        logger: Logger instance

    Returns:
        Halt handler function
    """
    def halt_handler(halt_info: Dict) -> None:
        import sys

        if logger:
            logger.critical("=" * 60)
            logger.critical(f"[{process_name}] EMERGENCY SHUTDOWN INITIATED")
            logger.critical(f"Crashed process: {halt_info.get('crashed_process')}")
            logger.critical(f"Reason: {halt_info.get('reason')}")
            logger.critical("=" * 60)

        # Save state if function provided
        if save_state_fn:
            try:
                if logger:
                    logger.info(f"[{process_name}] Saving state before shutdown...")
                save_state_fn()
                if logger:
                    logger.info(f"[{process_name}] State saved successfully")
            except Exception as e:
                if logger:
                    logger.error(f"[{process_name}] Failed to save state: {e}")

        # Run cleanup if function provided
        if cleanup_fn:
            try:
                if logger:
                    logger.info(f"[{process_name}] Running cleanup...")
                cleanup_fn()
            except Exception as e:
                if logger:
                    logger.error(f"[{process_name}] Cleanup error: {e}")

        if logger:
            logger.critical(f"[{process_name}] Shutdown complete - exiting")

        # Exit with error code
        sys.exit(1)

    return halt_handler
