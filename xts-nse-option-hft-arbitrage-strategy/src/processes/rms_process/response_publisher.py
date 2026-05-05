"""Response Publisher - Single responsibility: Publish risk responses."""

from src.shared.redis import HFTClient
from .risk_result import RiskResult
from .config import RMSConfig


class ResponsePublisher:
    """Publishes risk responses to OMS."""

    def __init__(self, client: HFTClient, logger=None):
        self.client = client
        self.logger = logger
        self.responses_published = 0
        self.approved_count = 0
        self.rejected_count = 0

    def publish(self, result: RiskResult) -> bool:
        """Publish risk response."""
        try:
            self.client.publish(
                stream=RMSConfig.STREAM_RISK_RESPONSES,
                data=result.to_dict()
            )
            self.responses_published += 1

            if result.approved:
                self.approved_count += 1
            else:
                self.rejected_count += 1

            if self.logger:
                status = "APPROVED" if result.approved else f"REJECTED: {result.reason}"
                self.logger.info(f"Risk response: {result.order_id} - {status}")

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Response publish failed: {e}")
            return False

    def get_stats(self) -> dict:
        return {
            "responses_published": self.responses_published,
            "approved": self.approved_count,
            "rejected": self.rejected_count,
        }
