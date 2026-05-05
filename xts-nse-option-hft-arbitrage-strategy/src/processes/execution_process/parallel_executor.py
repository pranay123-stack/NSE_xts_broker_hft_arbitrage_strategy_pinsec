"""Parallel Executor - Single responsibility: Execute multiple legs in parallel."""

import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Callable, Optional
from dataclasses import dataclass


@dataclass
class LegExecutionResult:
    """Result of single leg execution."""
    leg_id: str
    multileg_id: str
    success: bool
    exchange_order_id: str = ""
    rejection_reason: str = ""


class ParallelExecutor:
    """Executes multiple legs in parallel using thread pool.

    For HFT, all legs of a multi-leg order must be sent simultaneously
    to minimize slippage and execution risk.
    """

    def __init__(self, max_workers: int = 5, logger=None):
        """Initialize parallel executor.

        Args:
            max_workers: Maximum concurrent leg executions
            logger: Logger instance
        """
        self.max_workers = max_workers
        self.logger = logger
        self._executor = ThreadPoolExecutor(max_workers=max_workers)

    def execute_all_legs(
        self,
        multileg_id: str,
        legs: List[dict],
        place_order_fn: Callable[[dict], tuple],
    ) -> Dict[str, LegExecutionResult]:
        """Execute all legs in parallel.

        Args:
            multileg_id: Multi-leg order ID
            legs: List of leg dicts with order details
            place_order_fn: Function to place single order
                Returns (success, exchange_order_id, rejection_reason)

        Returns:
            Dict of leg_id -> LegExecutionResult
        """
        results: Dict[str, LegExecutionResult] = {}

        if self.logger:
            self.logger.info(
                f"Executing {len(legs)} legs in parallel for multileg {multileg_id}"
            )

        # Submit all legs to thread pool simultaneously
        futures = {}
        for leg in legs:
            leg_id = leg.get("leg_id")
            future = self._executor.submit(
                self._execute_single_leg,
                multileg_id,
                leg,
                place_order_fn,
            )
            futures[future] = leg_id

        # Collect results as they complete
        for future in as_completed(futures):
            leg_id = futures[future]
            try:
                result = future.result()
                results[leg_id] = result

                if self.logger:
                    status = "SUCCESS" if result.success else "FAILED"
                    self.logger.info(
                        f"Leg {leg_id} execution {status}: "
                        f"exchange_order_id={result.exchange_order_id}"
                    )

            except Exception as e:
                if self.logger:
                    self.logger.error(f"Leg {leg_id} execution error: {e}")

                results[leg_id] = LegExecutionResult(
                    leg_id=leg_id,
                    multileg_id=multileg_id,
                    success=False,
                    rejection_reason=str(e),
                )

        return results

    def _execute_single_leg(
        self,
        multileg_id: str,
        leg: dict,
        place_order_fn: Callable,
    ) -> LegExecutionResult:
        """Execute a single leg (runs in thread pool).

        Args:
            multileg_id: Multi-leg order ID
            leg: Leg order details
            place_order_fn: Function to place the order

        Returns:
            LegExecutionResult
        """
        leg_id = leg.get("leg_id")

        try:
            # Call the order placement function
            success, exchange_order_id, rejection_reason = place_order_fn(leg)

            return LegExecutionResult(
                leg_id=leg_id,
                multileg_id=multileg_id,
                success=success,
                exchange_order_id=exchange_order_id,
                rejection_reason=rejection_reason,
            )

        except Exception as e:
            return LegExecutionResult(
                leg_id=leg_id,
                multileg_id=multileg_id,
                success=False,
                rejection_reason=str(e),
            )

    def shutdown(self) -> None:
        """Shutdown the executor."""
        self._executor.shutdown(wait=True)
