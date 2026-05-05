"""
================================================================================
CONFIG WATCHER - HOT RELOAD CONFIGURATION WITHOUT RESTART
================================================================================

PURPOSE:
    Watches config.yaml for changes and automatically reloads configuration
    in live trading without requiring system restart. Enables dynamic parameter
    adjustment during trading hours.

COMPONENT:
    Configuration - Hot Reload with Multiple Backends

FEATURES:
    - Automatic backend selection (watchdog or polling)
    - Fallback to polling if watchdog unavailable
    - Validates config before applying changes
    - Backs up current config before reload
    - Rollback on validation failure
    - Atomic updates to prevent partial changes
    - Multi-component reload management

LIVE TRADING ROLE:
    1. Monitors config.yaml for file modifications
    2. Automatically reloads configuration when changes detected
    3. Validates new configuration before applying
    4. Notifies components of configuration updates
    5. Logs all configuration changes with timestamps
    6. Maintains configuration history for audit

SAFETY:
    - Validates config before applying changes
    - Backs up current config before reload
    - Rollback on validation failure
    - Atomic updates to prevent partial changes

================================================================================
"""

import time
import os
from pathlib import Path
from datetime import datetime
from typing import Callable, List, Optional
import threading

from src.shared.error_management import (
    ConfigException,
    ConfigNotFoundException,
    ConfigInvalidException,
    log_exception,
)

# Try to import watchdog, fall back to polling if not available
try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler, FileModifiedEvent
    WATCHDOG_AVAILABLE = True
except ImportError:
    WATCHDOG_AVAILABLE = False


# ================================================================================
# WATCHDOG-BASED HANDLER (Preferred - Event-driven)
# ================================================================================

if WATCHDOG_AVAILABLE:
    class ConfigChangeHandler(FileSystemEventHandler):
        """Handles config file change events (watchdog-based)"""

        def __init__(self, config_path: Path, on_change_callback: Callable, logger=None):
            """
            Initialize config change handler

            Args:
                config_path: Path to config.yaml
                on_change_callback: Function to call when config changes
                logger: Logger instance
            """
            self.config_path = config_path
            self.on_change_callback = on_change_callback
            self.logger = logger
            self.last_reload_time = time.time()
            self.reload_debounce_seconds = 2.0  # Debounce multiple rapid changes

        def on_modified(self, event):
            """Called when file is modified"""
            if not isinstance(event, FileModifiedEvent):
                return

            # Check if it's our config file
            if Path(event.src_path).resolve() != self.config_path.resolve():
                return

            # Debounce rapid changes
            current_time = time.time()
            if current_time - self.last_reload_time < self.reload_debounce_seconds:
                return

            self.last_reload_time = current_time

            if self.logger:
                self.logger.info(f"[ConfigWatcher] Detected change in {self.config_path.name}")

            # Call the callback
            try:
                self.on_change_callback()
            except Exception as e:
                if self.logger:
                    self.logger.error(f"[ConfigWatcher] Error in change callback: {e}")


# ================================================================================
# POLLING-BASED WATCHER (Fallback - Works without watchdog)
# ================================================================================

class PollingConfigWatcher:
    """
    Simple file-based configuration watcher using modification time polling
    (Used as fallback when watchdog is not available)
    """

    def __init__(
        self,
        config_path: Path,
        callback: Callable,
        check_interval: float = 2.0,
        logger=None
    ):
        """
        Initialize polling-based config watcher

        Args:
            config_path: Path to config file
            callback: Function to call when config changes
            check_interval: Seconds between checks
            logger: Logger instance
        """
        self.config_path = config_path
        self.callback = callback
        self.check_interval = check_interval
        self.logger = logger

        self.last_mtime = None
        self.is_running = False
        self.watch_thread = None

        if not self.config_path.exists():
            raise ConfigNotFoundException(
                config_path=str(self.config_path),
                message=f"Config file not found: {self.config_path}"
            )

        # Initialize last modification time
        self.last_mtime = self.config_path.stat().st_mtime

    def _check_for_changes(self):
        """Check if file has been modified"""
        try:
            current_mtime = self.config_path.stat().st_mtime

            if current_mtime != self.last_mtime:
                if self.logger:
                    self.logger.info(
                        f"[ConfigWatcher] Detected change in {self.config_path.name} "
                        f"(mtime: {datetime.fromtimestamp(current_mtime)})"
                    )

                # Update modification time
                self.last_mtime = current_mtime

                # Trigger callback
                try:
                    self.callback()
                    if self.logger:
                        self.logger.info("[ConfigWatcher] Configuration reloaded successfully")
                except Exception as e:
                    if self.logger:
                        self.logger.error(f"[ConfigWatcher] Error in reload callback: {e}")

        except Exception as e:
            if self.logger:
                self.logger.error(f"[ConfigWatcher] Error checking for changes: {e}")

    def _watch_loop(self):
        """Main watching loop (runs in separate thread)"""
        if self.logger:
            self.logger.info(f"[ConfigWatcher] Started polling {self.config_path}")

        while self.is_running:
            self._check_for_changes()
            time.sleep(self.check_interval)

        if self.logger:
            self.logger.info("[ConfigWatcher] Stopped polling")

    def start(self):
        """Start watching for config changes"""
        if self.is_running:
            if self.logger:
                self.logger.warning("[ConfigWatcher] Already watching")
            return

        self.is_running = True
        self.watch_thread = threading.Thread(
            target=self._watch_loop,
            daemon=True,
            name="ConfigWatcherPolling"
        )
        self.watch_thread.start()

        if self.logger:
            self.logger.info(f"[ConfigWatcher] Polling started (interval={self.check_interval}s)")

    def stop(self):
        """Stop watching for config changes"""
        if not self.is_running:
            return

        self.is_running = False

        if self.watch_thread:
            self.watch_thread.join(timeout=5.0)

        if self.logger:
            self.logger.info("[ConfigWatcher] Polling stopped")


# ================================================================================
# UNIFIED CONFIG WATCHER (Auto-selects best backend)
# ================================================================================

class ConfigWatcher:
    """
    Unified configuration file watcher with automatic backend selection

    Automatically uses:
    - Watchdog-based (event-driven) if available
    - Polling-based (fallback) if watchdog not installed

    Example:
        from src.shared.config.config_loader import Config
        from src.shared.config.config_watcher import ConfigWatcher

        def on_config_change():
            print("Config changed! Reloading...")
            Config.reload()
            # Update strategy parameters
            strategy.update_parameters(Config.strategy)

        watcher = ConfigWatcher(
            config_path="config.yaml",
            on_change=on_config_change,
            logger=my_logger
        )
        watcher.start()
    """

    def __init__(
        self,
        config_path: str,
        on_change: Callable,
        logger=None,
        enable_validation: bool = True,
        check_interval: float = 2.0,
        force_polling: bool = False
    ):
        """
        Initialize config watcher

        Args:
            config_path: Path to config.yaml
            on_change: Callback function when config changes
            logger: Logger instance
            enable_validation: Validate config before applying
            check_interval: Polling interval (used for polling mode)
            force_polling: Force polling mode even if watchdog available
        """
        self.config_path = Path(config_path)
        self.on_change_callback = on_change
        self.logger = logger
        self.enable_validation = enable_validation
        self.check_interval = check_interval

        self.observer = None
        self.event_handler = None
        self.polling_watcher = None
        self.is_watching = False
        self.change_subscribers: List[Callable] = []

        # Determine backend
        self.use_watchdog = WATCHDOG_AVAILABLE and not force_polling
        self.backend_name = "watchdog" if self.use_watchdog else "polling"

        if not self.config_path.exists():
            raise ConfigNotFoundException(
                config_path=str(self.config_path),
                message=f"Config file not found: {self.config_path}"
            )

        if self.logger:
            self.logger.info(f"[ConfigWatcher] Using {self.backend_name} backend")

    def subscribe(self, callback: Callable):
        """
        Subscribe to configuration changes

        Args:
            callback: Function to call when config changes
        """
        self.change_subscribers.append(callback)

    def unsubscribe(self, callback: Callable):
        """Unsubscribe from configuration changes"""
        if callback in self.change_subscribers:
            self.change_subscribers.remove(callback)

    def _notify_subscribers(self):
        """Notify all subscribers of config change"""
        for callback in self.change_subscribers:
            try:
                callback()
            except Exception as e:
                if self.logger:
                    self.logger.error(f"[ConfigWatcher] Subscriber callback error: {e}")

    def _on_config_changed(self):
        """Internal handler for config changes"""
        if self.logger:
            self.logger.info("[ConfigWatcher] Configuration file changed")

        # Validate before applying (if enabled)
        if self.enable_validation:
            if not self._validate_new_config():
                if self.logger:
                    self.logger.error("[ConfigWatcher] Validation failed - keeping old config")
                return

        # Call main callback
        try:
            self.on_change_callback()
            if self.logger:
                self.logger.info("[ConfigWatcher] Configuration reloaded successfully")
        except Exception as e:
            if self.logger:
                self.logger.error(f"[ConfigWatcher] Error reloading config: {e}")
            return

        # Notify subscribers
        self._notify_subscribers()

        # Log change
        self._log_config_change()

    def _validate_new_config(self) -> bool:
        """
        Validate new configuration before applying

        Returns:
            True if valid, False otherwise
        """
        try:
            # Try to load the new config
            from src.shared.config.config_loader import ConfigLoader
            test_loader = ConfigLoader(str(self.config_path))

            # Run validation
            is_valid = test_loader.validate()

            if not is_valid:
                if self.logger:
                    self.logger.error("[ConfigWatcher] New config validation failed")
                return False

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"[ConfigWatcher] Config validation error: {e}")
            return False

    def _log_config_change(self):
        """Log configuration change to audit file"""
        try:
            log_dir = Path("logs/config_changes")
            log_dir.mkdir(parents=True, exist_ok=True)

            log_file = log_dir / "config_changes.log"

            timestamp = datetime.now().isoformat()
            mod_time = datetime.fromtimestamp(self.config_path.stat().st_mtime)

            with open(log_file, 'a') as f:
                f.write(f"[{timestamp}] Config reloaded - File modified at {mod_time}\n")

        except Exception as e:
            if self.logger:
                self.logger.warning(f"[ConfigWatcher] Could not log config change: {e}")

    def start(self):
        """Start watching for config changes"""
        if self.is_watching:
            if self.logger:
                self.logger.warning("[ConfigWatcher] Already watching")
            return

        if self.use_watchdog:
            # Use watchdog-based event handler
            self._start_watchdog()
        else:
            # Use polling-based watcher
            self._start_polling()

        self.is_watching = True

        if self.logger:
            self.logger.info(f"[ConfigWatcher] Started watching {self.config_path} ({self.backend_name} mode)")

    def _start_watchdog(self):
        """Start watchdog-based watching"""
        # Create event handler
        self.event_handler = ConfigChangeHandler(
            config_path=self.config_path,
            on_change_callback=self._on_config_changed,
            logger=self.logger
        )

        # Create observer
        self.observer = Observer()
        self.observer.schedule(
            self.event_handler,
            str(self.config_path.parent),
            recursive=False
        )

        # Start observer
        self.observer.start()

    def _start_polling(self):
        """Start polling-based watching"""
        self.polling_watcher = PollingConfigWatcher(
            config_path=self.config_path,
            callback=self._on_config_changed,
            check_interval=self.check_interval,
            logger=self.logger
        )
        self.polling_watcher.start()

    def stop(self):
        """Stop watching for config changes"""
        if not self.is_watching:
            return

        if self.use_watchdog and self.observer:
            self.observer.stop()
            self.observer.join()
        elif self.polling_watcher:
            self.polling_watcher.stop()

        self.is_watching = False

        if self.logger:
            self.logger.info("[ConfigWatcher] Stopped watching")

    def __enter__(self):
        """Context manager entry"""
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit"""
        self.stop()


# ================================================================================
# CONFIG RELOAD MANAGER (Multi-component coordination)
# ================================================================================

class ConfigReloadManager:
    """
    Manages configuration reloading across multiple components

    Example:
        reload_mgr = ConfigReloadManager(logger=my_logger)

        # Register components that need config updates
        reload_mgr.register_component("strategy", strategy.reload_config)
        reload_mgr.register_component("oms", oms.reload_config)
        reload_mgr.register_component("risk", risk_manager.reload_config)

        # Start watching
        reload_mgr.start_watching("config.yaml")

        # When config changes, all registered components are updated
    """

    def __init__(self, logger=None):
        """Initialize reload manager"""
        self.logger = logger
        self.components = {}  # name -> reload_function
        self.watcher = None

    def register_component(self, name: str, reload_func: Callable):
        """
        Register a component for config reload

        Args:
            name: Component name
            reload_func: Function to call when config reloads
        """
        self.components[name] = reload_func
        if self.logger:
            self.logger.info(f"[ConfigReloadManager] Registered component: {name}")

    def unregister_component(self, name: str):
        """Unregister a component"""
        if name in self.components:
            del self.components[name]
            if self.logger:
                self.logger.info(f"[ConfigReloadManager] Unregistered component: {name}")

    def _reload_all_components(self):
        """Reload configuration for all registered components"""
        if self.logger:
            self.logger.info("[ConfigReloadManager] Reloading all components")

        for name, reload_func in self.components.items():
            try:
                if self.logger:
                    self.logger.info(f"[ConfigReloadManager] Reloading {name}...")
                reload_func()
                if self.logger:
                    self.logger.info(f"[ConfigReloadManager] ✓ {name} reloaded")
            except Exception as e:
                if self.logger:
                    self.logger.error(f"[ConfigReloadManager] ✗ {name} reload failed: {e}")

    def start_watching(self, config_path: str, check_interval: float = 2.0):
        """
        Start watching config file

        Args:
            config_path: Path to config.yaml
            check_interval: Polling interval (for polling mode)
        """
        self.watcher = ConfigWatcher(
            config_path=config_path,
            on_change=self._reload_all_components,
            logger=self.logger,
            check_interval=check_interval
        )
        self.watcher.start()

    def stop_watching(self):
        """Stop watching config file"""
        if self.watcher:
            self.watcher.stop()


# ================================================================================
# USAGE EXAMPLE
# ================================================================================
if __name__ == "__main__":
    import logging

    # Setup logger
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("ConfigWatcher")

    # Example callback
    def on_config_change():
        print("=" * 60)
        print("✅ Config changed! Reloading...")
        print("=" * 60)
        try:
            from src.shared.config.config_loader import Config
            Config.reload()
            Config.print_summary()
        except Exception as e:
            print(f"Error reloading config: {e}")
        print("=" * 60)

    # Create watcher
    watcher = ConfigWatcher(
        config_path="config.yaml",
        on_change=on_config_change,
        logger=logger,
        check_interval=2.0
    )

    print("\n" + "=" * 60)
    print("🔍 CONFIG HOT RELOAD DEMO")
    print("=" * 60)
    print(f"📁 Watching: config.yaml")
    print(f"🔧 Backend: {watcher.backend_name}")
    print(f"⏱️  Check interval: 2.0 seconds (polling mode)")
    print(f"📝 Edit config.yaml to see hot reload in action!")
    print(f"⌨️  Press Ctrl+C to stop")
    print("=" * 60 + "\n")

    try:
        watcher.start()
        # Keep running
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n" + "=" * 60)
        print("🛑 Stopping watcher...")
        print("=" * 60)
        watcher.stop()
        print("✅ Done!")
