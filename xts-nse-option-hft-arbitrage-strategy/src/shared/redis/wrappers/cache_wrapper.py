"""
Cache Wrapper - Redis Cache & Batch Operations
===============================================

Single source of truth for:
- Key-value caching with TTL
- Batch get/set operations (pipeline)
- Latest tick cache
"""

import json
import time
from typing import Dict, Any, Optional, List
from datetime import datetime

import redis


class CacheWrapper:
    """
    Redis Cache Wrapper

    Handles:
    - Simple key-value caching
    - TTL management
    - Batch operations using pipeline
    - Latest tick caching
    """

    # Default TTLs (seconds)
    DEFAULT_TTL = 300  # 5 minutes
    TICK_TTL = 60      # 1 minute for ticks

    def __init__(self, client: redis.Redis, logger=None):
        self.redis = client
        self.logger = logger

        # Metrics
        self.hits = 0
        self.misses = 0

    # ============================================================
    # BASIC CACHE OPERATIONS
    # ============================================================

    def get(self, key: str) -> Optional[Any]:
        """
        Get value from cache

        Args:
            key: Cache key

        Returns:
            Cached value or None
        """
        try:
            value = self.redis.get(key)
            if value is None:
                self.misses += 1
                return None

            self.hits += 1

            # Try to deserialize JSON
            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return value

        except Exception as e:
            if self.logger:
                self.logger.error(f"Cache get error for {key}: {e}")
            return None

    def set(
        self,
        key: str,
        value: Any,
        ttl: Optional[int] = None
    ) -> bool:
        """
        Set value in cache

        Args:
            key: Cache key
            value: Value to cache (auto-serialized if dict/list)
            ttl: Time to live in seconds (uses default if None)

        Returns:
            True if set successfully
        """
        try:
            ttl = ttl or self.DEFAULT_TTL

            # Serialize if needed
            if isinstance(value, (dict, list)):
                value = json.dumps(value)

            self.redis.setex(key, ttl, value)
            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Cache set error for {key}: {e}")
            return False

    def delete(self, key: str) -> bool:
        """Delete key from cache"""
        try:
            self.redis.delete(key)
            return True
        except:
            return False

    def exists(self, key: str) -> bool:
        """Check if key exists"""
        try:
            return self.redis.exists(key) > 0
        except:
            return False

    def ttl(self, key: str) -> int:
        """Get remaining TTL for key (-1 if no TTL, -2 if not exists)"""
        try:
            return self.redis.ttl(key)
        except:
            return -2

    # ============================================================
    # BATCH OPERATIONS (Pipeline)
    # ============================================================

    def batch_get(self, keys: List[str]) -> Dict[str, Any]:
        """
        Get multiple keys in one operation

        Args:
            keys: List of cache keys

        Returns:
            Dict of key -> value
        """
        if not keys:
            return {}

        try:
            pipe = self.redis.pipeline()
            for key in keys:
                pipe.get(key)

            values = pipe.execute()

            result = {}
            for key, value in zip(keys, values):
                if value is not None:
                    self.hits += 1
                    try:
                        result[key] = json.loads(value)
                    except (json.JSONDecodeError, TypeError):
                        result[key] = value
                else:
                    self.misses += 1

            return result

        except Exception as e:
            if self.logger:
                self.logger.error(f"Batch get error: {e}")
            return {}

    def batch_set(
        self,
        mapping: Dict[str, Any],
        ttl: Optional[int] = None
    ) -> bool:
        """
        Set multiple keys in one operation

        Args:
            mapping: Dict of key -> value
            ttl: TTL for all keys (uses default if None)

        Returns:
            True if all set successfully
        """
        if not mapping:
            return True

        try:
            ttl = ttl or self.DEFAULT_TTL
            pipe = self.redis.pipeline()

            for key, value in mapping.items():
                if isinstance(value, (dict, list)):
                    value = json.dumps(value)
                pipe.setex(key, ttl, value)

            pipe.execute()
            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Batch set error: {e}")
            return False

    def batch_delete(self, keys: List[str]) -> int:
        """
        Delete multiple keys

        Args:
            keys: List of keys to delete

        Returns:
            Number of keys deleted
        """
        if not keys:
            return 0

        try:
            return self.redis.delete(*keys)
        except:
            return 0

    # ============================================================
    # TICK CACHE (Latest tick per instrument)
    # ============================================================

    TICK_PREFIX = "tick:latest"

    def cache_tick(
        self,
        instrument_id: int,
        tick_data: Dict[str, Any]
    ) -> bool:
        """
        Cache latest tick for instrument

        Args:
            instrument_id: Instrument ID
            tick_data: Tick data dict

        Returns:
            True if cached
        """
        try:
            key = f"{self.TICK_PREFIX}:{instrument_id}"
            tick_data['cached_at'] = datetime.now().isoformat()

            # Use hash for tick data (faster access to fields)
            mapping = {}
            for k, v in tick_data.items():
                if isinstance(v, (dict, list)):
                    mapping[k] = json.dumps(v)
                else:
                    mapping[k] = str(v)

            self.redis.hset(key, mapping=mapping)
            self.redis.expire(key, self.TICK_TTL)
            return True

        except Exception as e:
            if self.logger:
                self.logger.error(f"Error caching tick {instrument_id}: {e}")
            return False

    def get_tick(self, instrument_id: int) -> Optional[Dict[str, Any]]:
        """
        Get latest cached tick for instrument

        Args:
            instrument_id: Instrument ID

        Returns:
            Tick data dict or None
        """
        try:
            key = f"{self.TICK_PREFIX}:{instrument_id}"
            data = self.redis.hgetall(key)

            if not data:
                return None

            # Convert values
            result = {}
            for k, v in data.items():
                try:
                    # Try numeric conversion
                    if '.' in v:
                        result[k] = float(v)
                    elif v.isdigit():
                        result[k] = int(v)
                    else:
                        result[k] = v
                except:
                    result[k] = v

            return result

        except Exception as e:
            if self.logger:
                self.logger.error(f"Error getting tick {instrument_id}: {e}")
            return None

    def get_ticks(self, instrument_ids: List[int]) -> Dict[int, Dict[str, Any]]:
        """
        Get latest ticks for multiple instruments (pipelined for HFT)

        Args:
            instrument_ids: List of instrument IDs

        Returns:
            Dict of instrument_id -> tick_data
        """
        if not instrument_ids:
            return {}

        try:
            # Use pipeline for single round-trip (HFT optimization)
            pipe = self.redis.pipeline(transaction=False)
            for instrument_id in instrument_ids:
                key = f"{self.TICK_PREFIX}:{instrument_id}"
                pipe.hgetall(key)

            results = pipe.execute()

            ticks = {}
            for i, data in enumerate(results):
                if data:
                    instrument_id = instrument_ids[i]
                    tick = {}
                    for k, v in data.items():
                        try:
                            if '.' in v:
                                tick[k] = float(v)
                            elif v.lstrip('-').isdigit():
                                tick[k] = int(v)
                            else:
                                tick[k] = v
                        except:
                            tick[k] = v
                    ticks[instrument_id] = tick

            return ticks

        except Exception as e:
            if self.logger:
                self.logger.error(f"Error getting ticks batch: {e}")
            return {}

    def get_tick_fields(
        self,
        instrument_id: int,
        fields: List[str]
    ) -> Optional[Dict[str, Any]]:
        """
        Get specific tick fields only (faster than HGETALL for partial data)

        Args:
            instrument_id: Instrument ID
            fields: List of fields to fetch (e.g., ['ltp', 'bid', 'ask'])

        Returns:
            Dict of field -> value
        """
        try:
            key = f"{self.TICK_PREFIX}:{instrument_id}"
            values = self.redis.hmget(key, fields)

            if not any(values):
                return None

            result = {}
            for i, field in enumerate(fields):
                v = values[i]
                if v is not None:
                    try:
                        if '.' in v:
                            result[field] = float(v)
                        elif v.lstrip('-').isdigit():
                            result[field] = int(v)
                        else:
                            result[field] = v
                    except:
                        result[field] = v

            return result

        except Exception as e:
            if self.logger:
                self.logger.error(f"Error getting tick fields {instrument_id}: {e}")
            return None

    def cache_ticks_batch(
        self,
        ticks: Dict[int, Dict[str, Any]]
    ) -> int:
        """
        Cache multiple ticks in single pipeline (HFT optimization)

        Args:
            ticks: Dict of instrument_id -> tick_data

        Returns:
            Number of ticks cached
        """
        if not ticks:
            return 0

        try:
            timestamp = datetime.now().isoformat()
            pipe = self.redis.pipeline(transaction=False)

            for instrument_id, tick_data in ticks.items():
                key = f"{self.TICK_PREFIX}:{instrument_id}"
                tick_data['cached_at'] = timestamp

                mapping = {}
                for k, v in tick_data.items():
                    if isinstance(v, (dict, list)):
                        mapping[k] = json.dumps(v)
                    else:
                        mapping[k] = str(v)

                pipe.hset(key, mapping=mapping)
                pipe.expire(key, self.TICK_TTL)

            results = pipe.execute()
            # Count successful HSET operations (every other result is EXPIRE)
            return sum(1 for i, r in enumerate(results) if i % 2 == 0 and r is not None)

        except Exception as e:
            if self.logger:
                self.logger.error(f"Batch tick cache failed: {e}")
            return 0

    # ============================================================
    # METRICS
    # ============================================================

    def get_metrics(self) -> Dict[str, Any]:
        """Get cache metrics"""
        total = self.hits + self.misses
        hit_rate = (self.hits / total * 100) if total > 0 else 0

        return {
            'hits': self.hits,
            'misses': self.misses,
            'total': total,
            'hit_rate': round(hit_rate, 2)
        }

    def reset_metrics(self) -> None:
        """Reset cache metrics"""
        self.hits = 0
        self.misses = 0
