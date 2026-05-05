"""
Stream Wrapper - Redis Streams with Crash Recovery
===================================================

Single source of truth for:
- Stream publish (XADD)
- Stream consume (XREADGROUP)
- Consumer groups
- Crash recovery (XPENDING/XCLAIM)
- Message acknowledgment (XACK)
"""

import json
import time
from typing import Dict, Any, Optional, Generator, List
from dataclasses import dataclass, field
from datetime import datetime

import redis

from src.shared.error_management import (
    RedisConnectionException,
    RedisStreamException,
    log_exception,
)


@dataclass
class StreamMessage:
    """Message from stream with metadata"""
    message_id: str
    stream: str
    data: Dict[str, Any]
    timestamp: float = field(default_factory=time.time)

    @property
    def age_ms(self) -> float:
        """Message age in milliseconds"""
        # Extract timestamp from message_id (format: timestamp-sequence)
        try:
            msg_timestamp = int(self.message_id.split('-')[0])
            return time.time() * 1000 - msg_timestamp
        except:
            return 0


@dataclass
class StreamConfig:
    """Stream configuration"""
    max_length: int = 10000
    block_ms: int = 100
    batch_size: int = 10
    idle_threshold_ms: int = 30000  # 30 seconds for XCLAIM
    max_retries: int = 3


class StreamWrapper:
    """
    Redis Streams Wrapper

    Handles:
    - Publishing to streams (XADD)
    - Consuming with consumer groups (XREADGROUP)
    - Crash recovery (XPENDING + XCLAIM)
    - Message acknowledgment (XACK)
    - Dead Letter Queue
    """

    DLQ_STREAM = "xts:dlq"

    def __init__(
        self,
        client: redis.Redis,
        config: Optional[StreamConfig] = None,
        logger=None
    ):
        self.redis = client
        self.config = config or StreamConfig()
        self.logger = logger

    def publish(
        self,
        stream: str,
        data: Dict[str, Any],
        maxlen: Optional[int] = None
    ) -> str:
        """
        Publish message to stream

        Args:
            stream: Stream name
            data: Message data (dict)
            maxlen: Max stream length (uses config default if None)

        Returns:
            Message ID
        """
        maxlen = maxlen or self.config.max_length

        # Serialize nested objects
        serialized = {}
        for key, value in data.items():
            if isinstance(value, (dict, list)):
                serialized[key] = json.dumps(value)
            else:
                serialized[key] = str(value)

        # Add metadata
        serialized['_timestamp'] = datetime.now().isoformat()

        message_id = self.redis.xadd(
            stream,
            serialized,
            maxlen=maxlen,
            approximate=True
        )

        return message_id

    def create_group(
        self,
        stream: str,
        group: str,
        start_id: str = '0'
    ) -> bool:
        """
        Create consumer group

        Args:
            stream: Stream name
            group: Consumer group name
            start_id: Start reading from ('0' = beginning, '$' = new only)

        Returns:
            True if created, False if already exists
        """
        try:
            self.redis.xgroup_create(
                stream,
                group,
                id=start_id,
                mkstream=True
            )
            if self.logger:
                self.logger.info(f"Created consumer group: {group} on {stream}")
            return True
        except redis.ResponseError as e:
            if 'BUSYGROUP' in str(e):
                return False  # Already exists
            raise

    def consume(
        self,
        stream: str,
        group: str,
        consumer: str,
        block_ms: Optional[int] = None,
        count: Optional[int] = None,
        recover_pending: bool = True
    ) -> Generator[StreamMessage, None, None]:
        """
        Consume messages from stream with crash recovery

        Args:
            stream: Stream name
            group: Consumer group name
            consumer: Consumer name
            block_ms: Block timeout in ms
            count: Max messages per read
            recover_pending: Recover PENDING messages first

        Yields:
            StreamMessage objects
        """
        block_ms = block_ms or self.config.block_ms
        count = count or self.config.batch_size

        # Ensure consumer group exists
        self.create_group(stream, group)

        # Step 1: Recover PENDING messages first (crash recovery)
        if recover_pending:
            yield from self._recover_pending(stream, group, consumer)

        # Step 2: Consume new messages
        while True:
            try:
                messages = self.redis.xreadgroup(
                    groupname=group,
                    consumername=consumer,
                    streams={stream: '>'},
                    count=count,
                    block=block_ms
                )

                if not messages:
                    continue

                for stream_name, message_list in messages:
                    for message_id, data in message_list:
                        # Deserialize nested objects
                        parsed_data = self._deserialize(data)

                        yield StreamMessage(
                            message_id=message_id,
                            stream=stream_name,
                            data=parsed_data
                        )

            except redis.ConnectionError as e:
                if self.logger:
                    self.logger.error(f"Redis connection error: {e}")
                raise RedisConnectionException(
                    host="unknown",
                    port=0,
                    message=f"Redis connection lost during consume: {e}"
                )

    def _recover_pending(
        self,
        stream: str,
        group: str,
        consumer: str
    ) -> Generator[StreamMessage, None, None]:
        """
        Recover PENDING messages (crash recovery)

        Uses XAUTOCLAIM (Redis 6.2+) for faster recovery, falls back to XPENDING+XCLAIM.

        Yields:
            StreamMessage for each recovered message
        """
        # Try XAUTOCLAIM first (Redis 6.2+) - single command vs XPENDING+XCLAIM
        try:
            yield from self._recover_with_xautoclaim(stream, group, consumer)
            return
        except redis.ResponseError as e:
            if 'unknown command' in str(e).lower():
                # Fall back to legacy method for older Redis
                if self.logger:
                    self.logger.debug("XAUTOCLAIM not available, using XPENDING+XCLAIM")
            else:
                raise

        # Legacy fallback: XPENDING + XCLAIM
        yield from self._recover_with_xclaim(stream, group, consumer)

    def _recover_with_xautoclaim(
        self,
        stream: str,
        group: str,
        consumer: str
    ) -> Generator[StreamMessage, None, None]:
        """
        Fast recovery using XAUTOCLAIM (Redis 6.2+).

        XAUTOCLAIM combines XPENDING + XCLAIM into single command.
        2-3x faster than legacy method.
        """
        start_id = '0-0'
        count = 100

        while True:
            # XAUTOCLAIM stream group consumer min-idle-time start [COUNT count]
            result = self.redis.xautoclaim(
                stream,
                group,
                consumer,
                min_idle_time=self.config.idle_threshold_ms,
                start_id=start_id,
                count=count
            )

            # result = [next_start_id, [[id, {data}], ...], [deleted_ids]]
            next_id, messages, deleted = result

            if not messages:
                break

            if self.logger:
                self.logger.info(f"XAUTOCLAIM recovered {len(messages)} messages")

            for msg_id, data in messages:
                parsed_data = self._deserialize(data)
                yield StreamMessage(
                    message_id=msg_id,
                    stream=stream,
                    data=parsed_data
                )

            # Continue from next cursor
            if next_id == '0-0' or not messages:
                break
            start_id = next_id

    def _recover_with_xclaim(
        self,
        stream: str,
        group: str,
        consumer: str
    ) -> Generator[StreamMessage, None, None]:
        """Legacy recovery using XPENDING + XCLAIM (pre-Redis 6.2)."""
        try:
            # Get pending messages for this consumer
            pending = self.redis.xpending_range(
                stream,
                group,
                min='-',
                max='+',
                count=100,
                consumername=consumer
            )

            if not pending:
                return

            if self.logger:
                self.logger.info(f"Recovering {len(pending)} pending messages (legacy)")

            for msg_info in pending:
                message_id = msg_info['message_id']
                idle_time = msg_info.get('time_since_delivered', 0)
                delivery_count = msg_info.get('times_delivered', 1)

                # Claim if idle too long or retry
                if idle_time >= self.config.idle_threshold_ms or delivery_count > 1:
                    claimed = self.redis.xclaim(
                        stream,
                        group,
                        consumer,
                        min_idle_time=0,
                        message_ids=[message_id]
                    )

                    for msg_id, data in claimed:
                        parsed_data = self._deserialize(data)

                        if self.logger:
                            self.logger.info(f"Recovered message: {msg_id}")

                        yield StreamMessage(
                            message_id=msg_id,
                            stream=stream,
                            data=parsed_data
                        )

        except redis.ConnectionError as e:
            if self.logger:
                self.logger.error(f"Connection error recovering pending: {e}")
            raise RedisConnectionException(
                host="unknown",
                port=0,
                message=f"Redis connection lost during pending recovery: {e}"
            )
        except Exception as e:
            if self.logger:
                self.logger.error(f"Error recovering pending: {e}")
            raise RedisStreamException(
                stream=stream,
                operation="recover_pending",
                message=f"Error recovering pending messages: {e}"
            )

    def ack(self, stream: str, group: str, message_id: str) -> bool:
        """
        Acknowledge message processing

        Args:
            stream: Stream name
            group: Consumer group name
            message_id: Message ID to acknowledge

        Returns:
            True if acknowledged
        """
        try:
            result = self.redis.xack(stream, group, message_id)
            return result > 0
        except Exception as e:
            if self.logger:
                self.logger.error(f"Error acknowledging message: {e}")
            return False

    def ack_message(self, message: StreamMessage, group: str) -> bool:
        """Acknowledge StreamMessage object"""
        return self.ack(message.stream, group, message.message_id)

    def move_to_dlq(
        self,
        message: StreamMessage,
        error: str,
        source_group: str
    ) -> str:
        """
        Move failed message to Dead Letter Queue

        Args:
            message: Failed message
            error: Error description
            source_group: Original consumer group

        Returns:
            DLQ message ID
        """
        dlq_data = {
            'original_stream': message.stream,
            'original_id': message.message_id,
            'original_data': json.dumps(message.data),
            'error': error,
            'source_group': source_group,
            'failed_at': datetime.now().isoformat()
        }

        dlq_id = self.publish(self.DLQ_STREAM, dlq_data)

        # Ack original message
        self.ack(message.stream, source_group, message.message_id)

        if self.logger:
            self.logger.warning(f"Moved message to DLQ: {message.message_id}")

        return dlq_id

    def get_stream_info(self, stream: str) -> Dict[str, Any]:
        """Get stream information"""
        try:
            info = self.redis.xinfo_stream(stream)
            return {
                'length': info.get('length', 0),
                'first_entry': info.get('first-entry'),
                'last_entry': info.get('last-entry'),
                'groups': info.get('groups', 0)
            }
        except redis.ResponseError:
            return {'length': 0, 'error': 'Stream does not exist'}

    def get_group_info(self, stream: str, group: str) -> Dict[str, Any]:
        """Get consumer group information"""
        try:
            groups = self.redis.xinfo_groups(stream)
            for g in groups:
                if g['name'] == group:
                    return {
                        'consumers': g.get('consumers', 0),
                        'pending': g.get('pending', 0),
                        'last_delivered_id': g.get('last-delivered-id')
                    }
            return {'error': 'Group not found'}
        except redis.ResponseError:
            return {'error': 'Stream does not exist'}

    def get_pending_count(self, stream: str, group: str) -> int:
        """Get count of pending messages"""
        try:
            info = self.redis.xpending(stream, group)
            return info.get('pending', 0) if info else 0
        except:
            return 0

    def _deserialize(self, data: Dict[str, str]) -> Dict[str, Any]:
        """Deserialize message data"""
        result = {}
        for key, value in data.items():
            if key.startswith('_'):
                continue  # Skip metadata
            try:
                # Try to parse as JSON
                result[key] = json.loads(value)
            except (json.JSONDecodeError, TypeError):
                result[key] = value
        return result

    # ============================================================
    # STREAM CLEANUP / FLUSH
    # ============================================================

    def trim_stream(self, stream: str, maxlen: int = None) -> int:
        """Trim stream to max length.

        Args:
            stream: Stream name
            maxlen: Max entries to keep (uses config default if None)

        Returns:
            Number of entries removed
        """
        maxlen = maxlen or self.config.max_length
        try:
            before = self.redis.xlen(stream)
            self.redis.xtrim(stream, maxlen=maxlen, approximate=False)
            after = self.redis.xlen(stream)
            removed = before - after

            if removed > 0 and self.logger:
                self.logger.info(f"Trimmed {removed} entries from {stream}")

            return removed
        except Exception as e:
            if self.logger:
                self.logger.error(f"Error trimming stream {stream}: {e}")
            return 0

    def flush_stream(self, stream: str) -> int:
        """Completely flush/delete a stream.

        Args:
            stream: Stream name

        Returns:
            Number of entries deleted
        """
        try:
            count = self.redis.xlen(stream)
            self.redis.delete(stream)

            if self.logger:
                self.logger.info(f"Flushed stream {stream} ({count} entries)")

            return count
        except Exception as e:
            if self.logger:
                self.logger.error(f"Error flushing stream {stream}: {e}")
            return 0

    def flush_old_messages(self, stream: str, max_age_ms: int) -> int:
        """Delete messages older than specified age.

        Args:
            stream: Stream name
            max_age_ms: Max age in milliseconds

        Returns:
            Number of entries removed
        """
        try:
            # Calculate cutoff timestamp
            cutoff_id = f"{int(time.time() * 1000) - max_age_ms}-0"

            # Get messages before cutoff
            messages = self.redis.xrange(stream, min='-', max=cutoff_id)

            if not messages:
                return 0

            # Delete old messages
            message_ids = [msg[0] for msg in messages]
            deleted = self.redis.xdel(stream, *message_ids)

            if deleted > 0 and self.logger:
                self.logger.info(f"Deleted {deleted} old messages from {stream}")

            return deleted
        except Exception as e:
            if self.logger:
                self.logger.error(f"Error flushing old messages from {stream}: {e}")
            return 0

    def delete_consumer_group(self, stream: str, group: str) -> bool:
        """Delete a consumer group.

        Args:
            stream: Stream name
            group: Consumer group name

        Returns:
            True if deleted
        """
        try:
            self.redis.xgroup_destroy(stream, group)
            if self.logger:
                self.logger.info(f"Deleted consumer group {group} from {stream}")
            return True
        except Exception as e:
            if self.logger:
                self.logger.error(f"Error deleting consumer group: {e}")
            return False

    def cleanup_idle_consumers(
        self,
        stream: str,
        group: str,
        max_idle_ms: int = 3600000  # 1 hour
    ) -> List[str]:
        """Remove idle consumers from group.

        Args:
            stream: Stream name
            group: Consumer group name
            max_idle_ms: Max idle time before removal

        Returns:
            List of removed consumer names
        """
        removed = []
        try:
            consumers = self.redis.xinfo_consumers(stream, group)

            for consumer in consumers:
                if consumer.get('idle', 0) > max_idle_ms:
                    name = consumer['name']
                    self.redis.xgroup_delconsumer(stream, group, name)
                    removed.append(name)

            if removed and self.logger:
                self.logger.info(f"Removed {len(removed)} idle consumers from {group}")

        except Exception as e:
            if self.logger:
                self.logger.error(f"Error cleaning up idle consumers: {e}")

        return removed
