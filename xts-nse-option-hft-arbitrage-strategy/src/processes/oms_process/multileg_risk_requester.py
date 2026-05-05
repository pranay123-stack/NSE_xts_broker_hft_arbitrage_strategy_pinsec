"""Multi-leg Risk Requester - Single responsibility: Send multi-leg orders to RMS with crash recovery."""

from typing import Generator, Tuple, Dict, Optional, Callable
from src.shared.redis import HFTClient
from src.shared.redis.wrappers import ResilientConsumer, RecoveryConfig
from .multileg_order import MultilegOrder
from .config import OMSConfig


class MultilegRiskRequester:
    """Sends multi-leg orders to RMS for aggregate risk check with automatic crash recovery.

    Uses ResilientConsumer for:
    - Auto-reconnect on Redis connection loss
    - Stream recreation on Redis crash/restart
    - Exponential backoff for retries
    """

    def __init__(
        self,
        client: HFTClient,
        logger=None,
        on_reconnect: Optional[Callable] = None
    ):
        self.client = client
        self.logger = logger
        self._on_reconnect = on_reconnect

        # Create resilient consumer for responses
        self._consumer = ResilientConsumer(
            client=client,
            stream=OMSConfig.STREAM_RISK_RESPONSES,
            group=OMSConfig.CONSUMER_GROUP,
            consumer_name="oms_multileg_risk_consumer",
            logger=logger,
            config=RecoveryConfig(
                max_reconnect_attempts=50,
                reconnect_delay_seconds=0.5,
                backoff_multiplier=1.5,
                max_backoff_seconds=10.0,
                stream_recreate_on_missing=True
            ),
            on_reconnect=self._handle_reconnect
        )

    def _handle_reconnect(self) -> None:
        """Handle reconnection - notify handler if callback provided."""
        if self.logger:
            self.logger.info("[MULTILEG_RISK_REQUESTER] Reconnected to Redis after crash recovery")
        if self._on_reconnect:
            self._on_reconnect()

    def send_request(self, multileg: MultilegOrder) -> bool:
        """Send multi-leg order to RMS.

        RMS will check:
        1. Aggregate position limits across all legs
        2. Aggregate order value
        3. Daily loss limits
        4. Per-leg limits

        Args:
            multileg: Multi-leg order

        Returns:
            True if sent successfully
        """
        try:
            # Build request with all legs
            request = {
                "multileg_id": multileg.multileg_id,
                "signal_id": multileg.signal_id,
                "strategy_id": multileg.strategy_id,
                "num_legs": multileg.num_legs,
                "total_quantity": multileg.total_quantity,
                "legs": [
                    {
                        "leg_id": leg.leg_id,
                        "leg_number": leg.leg_number,
                        "instrument_id": leg.instrument_id,
                        "symbol": leg.symbol,
                        "side": leg.side,
                        "quantity": leg.quantity,
                        "lots": leg.lots,
                        "lot_size": leg.lot_size,
                        "price": leg.price,
                        "order_type": leg.order_type,
                    }
                    for leg in multileg.legs
                ],
            }

            self.client.publish(
                stream=OMSConfig.STREAM_RISK_REQUESTS,
                data=request
            )

            if self.logger:
                self.logger.info(
                    f"Sent multileg {multileg.multileg_id} to RMS "
                    f"({multileg.num_legs} legs, {multileg.total_quantity} total qty)"
                )

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Failed to send multileg to RMS: {e}")
            return False

    def consume_responses(self) -> Generator[Tuple[str, bool, Dict], None, None]:
        """Consume multi-leg risk responses from RMS with automatic crash recovery.

        Yields:
            (multileg_id, approved, rejection_reasons)
            - approved: True if ALL legs approved
            - rejection_reasons: Dict of leg_id -> reason for rejected legs
        """
        for message in self._consumer.consume(
            block_ms=OMSConfig.BLOCK_MS,
            count=10
        ):
            try:
                data = message.data

                # Check if this is a multileg response
                if "multileg_id" in data:
                    multileg_id = data["multileg_id"]
                    approved = data.get("approved", False)
                    rejection_reasons = data.get("rejection_reasons", {})

                    # Ack the message
                    self._consumer.ack(message)

                    yield multileg_id, approved, rejection_reasons

            except Exception as e:
                if self.logger:
                    self.logger.error(f"Invalid multileg risk response: {e}")

    def stop(self) -> None:
        """Stop the consumer."""
        self._consumer.stop()

    def get_stats(self) -> dict:
        return {"is_running": self._consumer.is_running}
