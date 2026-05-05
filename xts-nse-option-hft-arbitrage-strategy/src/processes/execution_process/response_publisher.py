"""Response Publisher - Single responsibility: Publish execution responses to OMS."""

from src.shared.redis import HFTClient
from .execution_response import ExecutionResponse
from .config import ExecutionConfig


class ResponsePublisher:
    """Publishes execution responses to OMS."""

    def __init__(self, client: HFTClient, logger=None):
        self.client = client
        self.logger = logger
        self.responses_published = 0

    def publish(self, response: ExecutionResponse) -> bool:
        """Publish execution response to OMS."""
        try:
            self.client.publish(
                stream=ExecutionConfig.STREAM_EXECUTION_RESPONSES,
                data=response.to_dict()
            )
            self.responses_published += 1

            if self.logger:
                self.logger.debug(f"Execution response published: {response.order_id}")

            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Response publish failed: {e}")
            return False

    def get_stats(self) -> dict:
        return {"responses_published": self.responses_published}
