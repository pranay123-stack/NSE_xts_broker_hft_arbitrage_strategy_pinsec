"""
Process Supervisor - Auto-restart crashed processes
====================================================

Monitors all HFT processes and automatically restarts them if they crash.

Features:
- Monitors process heartbeats via Redis
- Auto-restarts crashed processes with configurable delay
- CRITICAL PROCESS HANDLING: OMS/Execution/RMS crash triggers kill switch
- State persistence before emergency shutdown
- Cross-process notification via Redis pub/sub
- Graceful shutdown on SIGINT/SIGTERM

Usage:
    from src.shared.monitoring.process_supervisor import ProcessSupervisor

    supervisor = ProcessSupervisor(logger=logger)
    supervisor.register("strategy", "src.processes.strategy_process.run")
    supervisor.register("oms", "src.processes.oms_process.run", critical=True)
    supervisor.start()
"""

import subprocess
import threading
import time
import signal
import sys
import json
import os
from typing import Dict, List, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime
import redis


# Redis keys for system-wide coordination
KILL_SWITCH_KEY = "rms:kill_switch"
SYSTEM_HALT_CHANNEL = "xts:system_halt"
SYSTEM_STATE_KEY = "xts:system_state"
CRASH_LOG_KEY = "xts:crash_log"


@dataclass
class ProcessConfig:
    """Configuration for a managed process."""
    name: str
    module: str  # Python module path (e.g., "src.processes.strategy_process.run")
    restart_delay: float = 2.0  # Seconds to wait before restart
    max_restarts: int = 10  # Max restarts within reset_window
    reset_window: int = 300  # Seconds to reset restart counter
    enabled: bool = True
    critical: bool = False  # If True, crash triggers system-wide halt

    # Runtime state
    process: Optional[subprocess.Popen] = field(default=None, repr=False)
    restart_count: int = 0
    last_restart: Optional[datetime] = None
    last_heartbeat: Optional[datetime] = None


class ProcessSupervisor:
    """
    Supervises HFT processes with automatic restart on crash.

    Process Crash Detection:
    1. Process exit (subprocess.poll() returns non-None)
    2. Missing heartbeat (no Redis heartbeat for heartbeat_timeout)

    Recovery (Non-Critical Process):
    1. Log the crash
    2. Wait restart_delay seconds
    3. Restart the process
    4. Increment restart counter
    5. If max_restarts exceeded, disable auto-restart

    Recovery (Critical Process - OMS/Execution/RMS):
    1. TRIGGER KILL SWITCH - Halt all trading immediately
    2. Notify all processes via Redis pub/sub
    3. Save system state to Redis/DB
    4. Stop all non-critical processes
    5. Wait for manual intervention (no auto-restart)
    """

    def __init__(
        self,
        redis_host: str = "localhost",
        redis_port: int = 6379,
        heartbeat_timeout: float = 30.0,  # Seconds without heartbeat = stalled
        check_interval: float = 5.0,  # How often to check processes
        logger=None
    ):
        self.redis_host = redis_host
        self.redis_port = redis_port
        self.heartbeat_timeout = heartbeat_timeout
        self.check_interval = check_interval
        self.logger = logger

        self._processes: Dict[str, ProcessConfig] = {}
        self._running = False
        self._system_halted = False  # True when critical process crashed
        self._monitor_thread: Optional[threading.Thread] = None
        self._redis: Optional[redis.Redis] = None

        # Setup signal handlers
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

    def register(
        self,
        name: str,
        module: str,
        restart_delay: float = 2.0,
        max_restarts: int = 10,
        enabled: bool = True,
        critical: bool = False
    ) -> None:
        """Register a process to be supervised.

        Args:
            critical: If True, crash triggers system-wide halt (OMS/Execution/RMS)
        """
        self._processes[name] = ProcessConfig(
            name=name,
            module=module,
            restart_delay=restart_delay,
            max_restarts=max_restarts,
            enabled=enabled,
            critical=critical
        )
        if self.logger:
            crit_str = " [CRITICAL]" if critical else ""
            self.logger.info(f"[SUPERVISOR] Registered process: {name}{crit_str} -> {module}")

    def start(self) -> None:
        """Start the supervisor and all registered processes."""
        if self.logger:
            self.logger.info("=" * 60)
            self.logger.info("PROCESS SUPERVISOR STARTING")
            self.logger.info("=" * 60)

        # Connect to Redis for heartbeat monitoring
        try:
            self._redis = redis.Redis(
                host=self.redis_host,
                port=self.redis_port,
                decode_responses=True
            )
            self._redis.ping()
        except Exception as e:
            if self.logger:
                self.logger.warning(f"[SUPERVISOR] Redis not available for heartbeat monitoring: {e}")
            self._redis = None

        # Start all registered processes
        self._running = True
        for name, config in self._processes.items():
            if config.enabled:
                self._start_process(name)

        # Start monitor thread
        self._monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._monitor_thread.start()

        if self.logger:
            self.logger.info(f"[SUPERVISOR] Started {len(self._processes)} processes")

        # Block main thread
        try:
            while self._running:
                time.sleep(1)
        except KeyboardInterrupt:
            self.stop()

    def stop(self) -> None:
        """Stop all processes gracefully."""
        if self.logger:
            self.logger.info("[SUPERVISOR] Stopping all processes...")

        self._running = False

        # Stop all processes
        for name, config in self._processes.items():
            self._stop_process(name)

        if self.logger:
            self.logger.info("[SUPERVISOR] All processes stopped")

    def _start_process(self, name: str) -> bool:
        """Start a single process."""
        config = self._processes.get(name)
        if not config:
            return False

        if config.process and config.process.poll() is None:
            # Already running
            return True

        try:
            # Start process as subprocess
            cmd = [sys.executable, "-B", "-m", config.module]
            config.process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                cwd="/home/pranay-hft/Desktop/_1_active_freelance_projects/pinsec_xts_hft_system/xts-hft-system_v4",
                env={
                    **dict(__import__('os').environ),
                    "PYTHONPATH": "/home/pranay-hft/Desktop/_1_active_freelance_projects/pinsec_xts_hft_system/xts-hft-system_v4"
                }
            )

            config.last_restart = datetime.now()

            if self.logger:
                self.logger.info(f"[SUPERVISOR] Started {name} (PID: {config.process.pid})")

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"[SUPERVISOR] Failed to start {name}: {e}")
            return False

    def _stop_process(self, name: str) -> None:
        """Stop a single process."""
        config = self._processes.get(name)
        if not config or not config.process:
            return

        try:
            config.process.terminate()
            config.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            config.process.kill()
        except Exception as e:
            if self.logger:
                self.logger.error(f"[SUPERVISOR] Error stopping {name}: {e}")

        config.process = None

    def _restart_process(self, name: str, reason: str) -> None:
        """Restart a crashed process."""
        config = self._processes.get(name)
        if not config:
            return

        # CRITICAL PROCESS CRASH - Trigger system halt
        if config.critical:
            self._handle_critical_crash(name, reason)
            return

        # Non-critical process - normal restart logic
        # Check restart limit
        now = datetime.now()
        if config.last_restart:
            elapsed = (now - config.last_restart).total_seconds()
            if elapsed > config.reset_window:
                # Reset counter
                config.restart_count = 0

        config.restart_count += 1

        if config.restart_count > config.max_restarts:
            if self.logger:
                self.logger.error(
                    f"[SUPERVISOR] {name} exceeded max restarts ({config.max_restarts}), "
                    "disabling auto-restart"
                )
            config.enabled = False
            return

        if self.logger:
            self.logger.warning(
                f"[SUPERVISOR] {name} crashed ({reason}), "
                f"restarting in {config.restart_delay}s "
                f"(restart {config.restart_count}/{config.max_restarts})"
            )

        time.sleep(config.restart_delay)

        # Stop any zombie process
        self._stop_process(name)

        # Restart
        self._start_process(name)

    def _handle_critical_crash(self, name: str, reason: str) -> None:
        """Handle crash of critical process (OMS/Execution/RMS).

        This triggers a system-wide halt:
        1. Trigger kill switch
        2. Notify all processes
        3. Save system state
        4. Stop all processes
        5. Wait for manual intervention
        """
        if self._system_halted:
            # Already handling a critical crash
            return

        self._system_halted = True
        crash_time = datetime.now().isoformat()

        if self.logger:
            self.logger.critical("=" * 60)
            self.logger.critical(f"CRITICAL PROCESS CRASH: {name}")
            self.logger.critical(f"Reason: {reason}")
            self.logger.critical("INITIATING EMERGENCY SHUTDOWN")
            self.logger.critical("=" * 60)

        try:
            # Step 1: Trigger Kill Switch
            self._trigger_kill_switch(name, reason, crash_time)

            # Step 2: Notify all processes via pub/sub
            self._publish_system_halt(name, reason, crash_time)

            # Step 3: Save system state
            self._save_system_state(name, reason, crash_time)

            # Step 4: Log crash details
            self._log_crash(name, reason, crash_time)

            # Step 5: Stop all processes gracefully
            self._emergency_stop_all()

            if self.logger:
                self.logger.critical("=" * 60)
                self.logger.critical("SYSTEM HALTED - MANUAL INTERVENTION REQUIRED")
                self.logger.critical("To restart: Clear kill switch and restart supervisor")
                self.logger.critical(f"  redis-cli DEL {KILL_SWITCH_KEY}")
                self.logger.critical("=" * 60)

        except Exception as e:
            if self.logger:
                self.logger.error(f"[SUPERVISOR] Error during critical crash handling: {e}")

    def _trigger_kill_switch(self, process: str, reason: str, crash_time: str) -> None:
        """Activate the kill switch to halt all trading."""
        if not self._redis:
            return

        try:
            kill_data = {
                "triggered_by": "SUPERVISOR",
                "process": process,
                "reason": f"CRITICAL_CRASH: {reason}",
                "timestamp": crash_time,
                "active": "true"
            }
            self._redis.hset(KILL_SWITCH_KEY, mapping=kill_data)

            if self.logger:
                self.logger.critical(f"[KILL SWITCH] ACTIVATED - {process} crash")

        except Exception as e:
            if self.logger:
                self.logger.error(f"[SUPERVISOR] Failed to trigger kill switch: {e}")

    def _publish_system_halt(self, process: str, reason: str, crash_time: str) -> None:
        """Notify all processes to halt via Redis pub/sub."""
        if not self._redis:
            return

        try:
            halt_message = json.dumps({
                "event": "SYSTEM_HALT",
                "crashed_process": process,
                "reason": reason,
                "timestamp": crash_time,
                "action": "STOP_TRADING"
            })
            self._redis.publish(SYSTEM_HALT_CHANNEL, halt_message)

            if self.logger:
                self.logger.info(f"[SUPERVISOR] Published SYSTEM_HALT to {SYSTEM_HALT_CHANNEL}")

        except Exception as e:
            if self.logger:
                self.logger.error(f"[SUPERVISOR] Failed to publish system halt: {e}")

    def _save_system_state(self, crashed_process: str, reason: str, crash_time: str) -> None:
        """Save current system state for recovery."""
        if not self._redis:
            return

        try:
            # Collect state from all running processes
            state = {
                "crash_time": crash_time,
                "crashed_process": crashed_process,
                "crash_reason": reason,
                "processes": {}
            }

            for name, config in self._processes.items():
                running = config.process and config.process.poll() is None
                state["processes"][name] = {
                    "running": running,
                    "pid": config.process.pid if running else None,
                    "critical": config.critical,
                    "restart_count": config.restart_count,
                    "last_heartbeat": config.last_heartbeat.isoformat() if config.last_heartbeat else None
                }

            # Save to Redis
            self._redis.set(SYSTEM_STATE_KEY, json.dumps(state))

            if self.logger:
                self.logger.info(f"[SUPERVISOR] System state saved to {SYSTEM_STATE_KEY}")

        except Exception as e:
            if self.logger:
                self.logger.error(f"[SUPERVISOR] Failed to save system state: {e}")

    def _log_crash(self, process: str, reason: str, crash_time: str) -> None:
        """Log crash to Redis for audit trail."""
        if not self._redis:
            return

        try:
            crash_entry = json.dumps({
                "process": process,
                "reason": reason,
                "timestamp": crash_time,
                "type": "CRITICAL"
            })
            self._redis.lpush(CRASH_LOG_KEY, crash_entry)
            # Keep last 100 crashes
            self._redis.ltrim(CRASH_LOG_KEY, 0, 99)

            if self.logger:
                self.logger.info(f"[SUPERVISOR] Crash logged to {CRASH_LOG_KEY}")

        except Exception as e:
            if self.logger:
                self.logger.error(f"[SUPERVISOR] Failed to log crash: {e}")

    def _emergency_stop_all(self) -> None:
        """Stop all processes during emergency shutdown."""
        if self.logger:
            self.logger.warning("[SUPERVISOR] Emergency stop - stopping all processes")

        self._running = False

        for name, config in self._processes.items():
            try:
                self._stop_process(name)
                if self.logger:
                    self.logger.info(f"[SUPERVISOR] Stopped {name}")
            except Exception as e:
                if self.logger:
                    self.logger.error(f"[SUPERVISOR] Failed to stop {name}: {e}")

    def _monitor_loop(self) -> None:
        """Monitor loop - check process health."""
        while self._running:
            try:
                for name, config in self._processes.items():
                    if not config.enabled:
                        continue

                    # Check if process exited
                    if config.process:
                        exit_code = config.process.poll()
                        if exit_code is not None:
                            self._restart_process(name, f"exit code {exit_code}")
                            continue
                    else:
                        # Process never started or was stopped
                        self._start_process(name)
                        continue

                    # Check heartbeat (if Redis available)
                    # Heartbeat key format: "heartbeat:{process}" (set via setex with TTL)
                    if self._redis:
                        try:
                            heartbeat = self._redis.get(f"heartbeat:{name}")
                            if heartbeat:
                                config.last_heartbeat = datetime.fromisoformat(heartbeat)
                            else:
                                # No heartbeat key = either expired or never set
                                # Only restart if process has been running for a while
                                if config.last_restart:
                                    running_time = (datetime.now() - config.last_restart).total_seconds()
                                    if running_time > self.heartbeat_timeout:
                                        self._restart_process(
                                            name,
                                            f"no heartbeat (process running {running_time:.0f}s)"
                                        )
                        except Exception as e:
                            pass  # Redis error, skip heartbeat check

                time.sleep(self.check_interval)

            except Exception as e:
                if self.logger:
                    self.logger.error(f"[SUPERVISOR] Monitor error: {e}")
                time.sleep(self.check_interval)

    def _signal_handler(self, signum, frame) -> None:
        """Handle SIGINT/SIGTERM."""
        if self.logger:
            self.logger.info(f"[SUPERVISOR] Received signal {signum}")
        self.stop()
        sys.exit(0)

    def get_status(self) -> Dict:
        """Get status of all processes."""
        status = {}
        for name, config in self._processes.items():
            running = config.process and config.process.poll() is None
            status[name] = {
                "running": running,
                "pid": config.process.pid if running else None,
                "enabled": config.enabled,
                "restart_count": config.restart_count,
                "last_restart": config.last_restart.isoformat() if config.last_restart else None,
                "last_heartbeat": config.last_heartbeat.isoformat() if config.last_heartbeat else None,
            }
        return status


# Convenience function to run supervisor with all processes
def run_all_processes(logger=None):
    """Run all HFT processes under supervisor.

    Process Classification:
    - CRITICAL (crash = system halt): OMS, Execution, RMS
    - NON-CRITICAL (crash = auto-restart): MarketData, Strategy, PositionManager
    """
    supervisor = ProcessSupervisor(logger=logger)

    # Register NON-CRITICAL processes (auto-restart on crash)
    supervisor.register(
        "market_data", "src.processes.market_data_process.run",
        restart_delay=1.0, critical=False
    )
    supervisor.register(
        "strategy", "src.processes.strategy_process.run",
        restart_delay=2.0, critical=False
    )
    supervisor.register(
        "position_manager", "src.processes.position_manager_process.run",
        restart_delay=2.0, critical=False
    )

    # Register CRITICAL processes (crash = system halt, no auto-restart)
    supervisor.register(
        "oms", "src.processes.oms_process.run",
        restart_delay=2.0, critical=True
    )
    supervisor.register(
        "rms", "src.processes.rms_process.run",
        restart_delay=2.0, critical=True
    )
    supervisor.register(
        "execution", "src.processes.execution_process.run",
        restart_delay=2.0, critical=True
    )

    # Start supervisor (blocks)
    supervisor.start()


if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
    logger = logging.getLogger(__name__)
    run_all_processes(logger)
