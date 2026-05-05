"""Multi-leg Response Publisher - Single responsibility: Publish multi-leg risk responses."""

from src.shared.redis import HFTClient
from .config import RMSConfig
from .multileg_risk_check import MultilegRiskResult


class MultilegResponsePublisher:
    """Publishes multi-leg risk check responses to OMS."""

    def __init__(self, client: HFTClient, logger=None):
        self.client = client
        self.logger = logger

    def publish(self, result: MultilegRiskResult) -> bool:
        """Publish multi-leg risk result.

        Args:
            result: MultilegRiskResult

        Returns:
            True if published successfully
        """
        try:
            response = {
                "multileg_id": result.multileg_id,
                "approved": result.approved,
                "rejection_reasons": result.rejection_reasons,
            }

            self.client.publish(
                stream=RMSConfig.STREAM_RISK_RESPONSES,
                data=response
            )

            if self.logger:
                status = "APPROVED" if result.approved else "REJECTED"
                self.logger.info(f"Multileg {result.multileg_id} risk response: {status}")

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Failed to publish multileg response: {e}")
            return False
