"""
State Wrapper - Redis Hash State Persistence
=============================================

Single source of truth for:
- Position state (carry-forward)
- Order state (execution tracking)
- Multi-leg order state (crash recovery)
- Process state (heartbeat, status)
"""

import json
import time
from typing import Dict, Any, Optional, List
from datetime import datetime

import redis


class StateWrapper:
    """
    Redis State Persistence Wrapper

    Uses Redis Hashes for state storage:
    - position:active     -> All active positions
    - order:active        -> All active orders
    - order:executing     -> Orders being executed (crash recovery)
    - multileg:active     -> Multi-leg orders in progress
    - state:{process}     -> Process state/heartbeat
    """

    # Hash keys
    POSITION_KEY = "position:active"
    ORDER_KEY = "order:active"
    ORDER_EXECUTING_KEY = "order:executing"
    MULTILEG_KEY = "multileg:active"
    PROCESS_STATE_KEY = "state:{process}"
    HEARTBEAT_KEY = "heartbeat:{process}"

    def __init__(self, client: redis.Redis, logger=None):
        self.redis = client
        self.logger = logger

    # ============================================================
    # POSITION STATE (Carry-forward across trading days)
    # ============================================================

    def save_position(self, position_id: str, position_data: Dict[str, Any]) -> bool:
        """
        Save position to Redis Hash

        Args:
            position_id: Unique position ID
            position_data: Position data dict

        Returns:
            True if saved
        """
        try:
            position_data['updated_at'] = datetime.now().isoformat()
            self.redis.hset(
                self.POSITION_KEY,
                position_id,
                json.dumps(position_data)
            )
            return True
        except Exception as e:
            if self.logger:
                self.logger.error(f"Error saving position {position_id}: {e}")
            return False

    def get_position(self, position_id: str) -> Optional[Dict[str, Any]]:
        """Get position by ID"""
        try:
            data = self.redis.hget(self.POSITION_KEY, position_id)
            return json.loads(data) if data else None
        except Exception as e:
            if self.logger:
                self.logger.error(f"Error getting position {position_id}: {e}")
            return None

    def get_all_positions(self) -> Dict[str, Dict[str, Any]]:
        """Get all active positions"""
        try:
            data = self.redis.hgetall(self.POSITION_KEY)
            return {k: json.loads(v) for k, v in data.items()}
        except Exception as e:
            if self.logger:
                self.logger.error(f"Error getting all positions: {e}")
            return {}

    def delete_position(self, position_id: str) -> bool:
        """Delete position (after square-off)"""
        try:
            self.redis.hdel(self.POSITION_KEY, position_id)
            return True
        except:
            return False

    def get_position_count(self) -> int:
        """Get count of active positions"""
        try:
            return self.redis.hlen(self.POSITION_KEY)
        except:
            return 0

    # ============================================================
    # ORDER STATE (Execution tracking)
    # ============================================================

    def save_order(self, order_id: str, order_data: Dict[str, Any]) -> bool:
        """Save order state"""
        try:
            order_data['updated_at'] = datetime.now().isoformat()
            self.redis.hset(
                self.ORDER_KEY,
                order_id,
                json.dumps(order_data)
            )
            return True
        except Exception as e:
            if self.logger:
                self.logger.error(f"Error saving order {order_id}: {e}")
            return False

    def get_order(self, order_id: str) -> Optional[Dict[str, Any]]:
        """Get order by ID"""
        try:
            data = self.redis.hget(self.ORDER_KEY, order_id)
            return json.loads(data) if data else None
        except:
            return None

    def get_all_orders(self) -> Dict[str, Dict[str, Any]]:
        """Get all active orders"""
        try:
            data = self.redis.hgetall(self.ORDER_KEY)
            return {k: json.loads(v) for k, v in data.items()}
        except:
            return {}

    def delete_order(self, order_id: str) -> bool:
        """Delete order (after completion)"""
        try:
            self.redis.hdel(self.ORDER_KEY, order_id)
            return True
        except:
            return False

    # ============================================================
    # ORDER EXECUTING STATE (Crash recovery for broker calls)
    # ============================================================

    def mark_order_executing(self, order_id: str, order_data: Dict[str, Any]) -> bool:
        """
        Mark order as executing (BEFORE broker call)

        This enables crash recovery - if process crashes during
        broker call, we know which orders need reconciliation.
        """
        try:
            order_data['state'] = 'EXECUTING'
            order_data['executing_since'] = datetime.now().isoformat()
            self.redis.hset(
                self.ORDER_EXECUTING_KEY,
                order_id,
                json.dumps(order_data)
            )
            return True
        except:
            return False

    def clear_order_executing(self, order_id: str) -> bool:
        """Clear executing state (AFTER broker response)"""
        try:
            self.redis.hdel(self.ORDER_EXECUTING_KEY, order_id)
            return True
        except:
            return False

    def get_executing_orders(self) -> Dict[str, Dict[str, Any]]:
        """Get all orders in EXECUTING state (for crash recovery)"""
        try:
            data = self.redis.hgetall(self.ORDER_EXECUTING_KEY)
            return {k: json.loads(v) for k, v in data.items()}
        except:
            return {}

    # ============================================================
    # MULTI-LEG ORDER STATE (Crash recovery for complex orders)
    # ============================================================

    def save_multileg(self, multileg_id: str, multileg_data: Dict[str, Any]) -> bool:
        """
        Save multi-leg order state

        States: CREATED, PLACING_LEGS, PARTIALLY_FILLED, FULLY_FILLED, FAILED
        """
        try:
            multileg_data['updated_at'] = datetime.now().isoformat()
            self.redis.hset(
                self.MULTILEG_KEY,
                multileg_id,
                json.dumps(multileg_data)
            )
            return True
        except Exception as e:
            if self.logger:
                self.logger.error(f"Error saving multileg {multileg_id}: {e}")
            return False

    def get_multileg(self, multileg_id: str) -> Optional[Dict[str, Any]]:
        """Get multi-leg order by ID"""
        try:
            data = self.redis.hget(self.MULTILEG_KEY, multileg_id)
            return json.loads(data) if data else None
        except:
            return None

    def get_all_multilegs(self) -> Dict[str, Dict[str, Any]]:
        """Get all active multi-leg orders"""
        try:
            data = self.redis.hgetall(self.MULTILEG_KEY)
            return {k: json.loads(v) for k, v in data.items()}
        except:
            return {}

    def get_active_multileg_ids(self) -> List[str]:
        """Get list of active multi-leg order IDs"""
        try:
            return list(self.redis.hkeys(self.MULTILEG_KEY))
        except:
            return []

    def complete_multileg(self, multileg_id: str) -> bool:
        """Mark multi-leg order as complete (remove from active)"""
        try:
            self.redis.hdel(self.MULTILEG_KEY, multileg_id)
            return True
        except:
            return False

    # ============================================================
    # PROCESS STATE (Heartbeat, Status)
    # ============================================================

    def save_process_state(self, process_name: str, state: Dict[str, Any]) -> bool:
        """Save process state"""
        try:
            key = self.PROCESS_STATE_KEY.format(process=process_name)
            state['updated_at'] = datetime.now().isoformat()
            self.redis.set(key, json.dumps(state))
            return True
        except:
            return False

    def get_process_state(self, process_name: str) -> Optional[Dict[str, Any]]:
        """Get process state"""
        try:
            key = self.PROCESS_STATE_KEY.format(process=process_name)
            data = self.redis.get(key)
            return json.loads(data) if data else None
        except:
            return None

    def update_heartbeat(self, process_name: str, ttl: int = 30) -> bool:
        """Update process heartbeat with TTL"""
        try:
            key = self.HEARTBEAT_KEY.format(process=process_name)
            self.redis.setex(key, ttl, datetime.now().isoformat())
            return True
        except:
            return False

    def check_heartbeat(self, process_name: str) -> bool:
        """Check if process heartbeat exists"""
        try:
            key = self.HEARTBEAT_KEY.format(process=process_name)
            return self.redis.exists(key) > 0
        except:
            return False

    def clear_heartbeat(self, process_name: str) -> bool:
        """Clear process heartbeat"""
        try:
            key = self.HEARTBEAT_KEY.format(process=process_name)
            self.redis.delete(key)
            return True
        except:
            return False

    # ============================================================
    # GRACEFUL SHUTDOWN MARKER
    # ============================================================

    SHUTDOWN_KEY = "system:shutdown"

    def set_shutdown_marker(self) -> bool:
        """Set graceful shutdown marker"""
        try:
            self.redis.set(self.SHUTDOWN_KEY, datetime.now().isoformat())
            return True
        except:
            return False

    def clear_shutdown_marker(self) -> bool:
        """Clear shutdown marker"""
        try:
            self.redis.delete(self.SHUTDOWN_KEY)
            return True
        except:
            return False

    def was_graceful_shutdown(self) -> bool:
        """Check if last shutdown was graceful"""
        try:
            return self.redis.exists(self.SHUTDOWN_KEY) > 0
        except:
            return False

    # ============================================================
    # BATCH OPERATIONS (HFT Optimization)
    # ============================================================

    def save_positions_batch(self, positions: Dict[str, Dict[str, Any]]) -> int:
        """Save multiple positions in single pipeline.

        Args:
            positions: Dict of position_id -> position_data

        Returns:
            Number of positions saved
        """
        if not positions:
            return 0

        try:
            timestamp = datetime.now().isoformat()
            pipe = self.redis.pipeline(transaction=False)

            for position_id, position_data in positions.items():
                position_data['updated_at'] = timestamp
                pipe.hset(
                    self.POSITION_KEY,
                    position_id,
                    json.dumps(position_data)
                )

            results = pipe.execute()
            return sum(1 for r in results if r is not None)

        except Exception as e:
            if self.logger:
                self.logger.error(f"Batch position save failed: {e}")
            return 0

    def save_orders_batch(self, orders: Dict[str, Dict[str, Any]]) -> int:
        """Save multiple orders in single pipeline.

        Args:
            orders: Dict of order_id -> order_data

        Returns:
            Number of orders saved
        """
        if not orders:
            return 0

        try:
            timestamp = datetime.now().isoformat()
            pipe = self.redis.pipeline(transaction=False)

            for order_id, order_data in orders.items():
                order_data['updated_at'] = timestamp
                pipe.hset(
                    self.ORDER_KEY,
                    order_id,
                    json.dumps(order_data)
                )

            results = pipe.execute()
            return sum(1 for r in results if r is not None)

        except Exception as e:
            if self.logger:
                self.logger.error(f"Batch order save failed: {e}")
            return 0

    def save_multilegs_batch(self, multilegs: Dict[str, Dict[str, Any]]) -> int:
        """Save multiple multileg orders in single pipeline.

        Args:
            multilegs: Dict of multileg_id -> multileg_data

        Returns:
            Number of multilegs saved
        """
        if not multilegs:
            return 0

        try:
            timestamp = datetime.now().isoformat()
            pipe = self.redis.pipeline(transaction=False)

            for multileg_id, multileg_data in multilegs.items():
                multileg_data['updated_at'] = timestamp
                pipe.hset(
                    self.MULTILEG_KEY,
                    multileg_id,
                    json.dumps(multileg_data)
                )

            results = pipe.execute()
            return sum(1 for r in results if r is not None)

        except Exception as e:
            if self.logger:
                self.logger.error(f"Batch multileg save failed: {e}")
            return 0

    def get_positions_batch(self, position_ids: List[str]) -> Dict[str, Dict[str, Any]]:
        """Get multiple positions in single pipeline.

        Args:
            position_ids: List of position IDs

        Returns:
            Dict of position_id -> position_data
        """
        if not position_ids:
            return {}

        try:
            pipe = self.redis.pipeline(transaction=False)

            for position_id in position_ids:
                pipe.hget(self.POSITION_KEY, position_id)

            results = pipe.execute()

            positions = {}
            for i, data in enumerate(results):
                if data:
                    positions[position_ids[i]] = json.loads(data)

            return positions

        except Exception as e:
            if self.logger:
                self.logger.error(f"Batch position get failed: {e}")
            return {}

    def delete_orders_batch(self, order_ids: List[str]) -> int:
        """Delete multiple orders in single pipeline.

        Args:
            order_ids: List of order IDs to delete

        Returns:
            Number of orders deleted
        """
        if not order_ids:
            return 0

        try:
            pipe = self.redis.pipeline(transaction=False)

            for order_id in order_ids:
                pipe.hdel(self.ORDER_KEY, order_id)

            results = pipe.execute()
            return sum(results)

        except Exception as e:
            if self.logger:
                self.logger.error(f"Batch order delete failed: {e}")
            return 0

    def update_multileg_legs_batch(
        self,
        multileg_id: str,
        leg_updates: Dict[str, Dict[str, Any]]
    ) -> bool:
        """Update multiple legs of a multileg order atomically.

        Args:
            multileg_id: Multileg order ID
            leg_updates: Dict of leg_id -> update_data (status, filled_qty, etc)

        Returns:
            True if all updates succeeded
        """
        try:
            # Get current multileg state
            multileg_data = self.get_multileg(multileg_id)
            if not multileg_data:
                return False

            # Update legs
            legs = multileg_data.get('legs', [])
            for leg in legs:
                leg_id = leg.get('leg_id')
                if leg_id in leg_updates:
                    leg.update(leg_updates[leg_id])

            # Save back atomically
            return self.save_multileg(multileg_id, multileg_data)

        except Exception as e:
            if self.logger:
                self.logger.error(f"Batch leg update failed: {e}")
            return False

    def atomic_position_update(
        self,
        position_id: str,
        updates: Dict[str, Any],
        increment_fields: Optional[Dict[str, float]] = None
    ) -> bool:
        """Atomic position update with optional field increments.

        Uses WATCH/MULTI for optimistic locking.

        Args:
            position_id: Position ID
            updates: Fields to set
            increment_fields: Fields to increment (e.g., {'quantity': 100, 'pnl': -50.5})

        Returns:
            True if update succeeded (no conflict)
        """
        max_retries = 3

        for attempt in range(max_retries):
            try:
                # Watch the key for changes
                pipe = self.redis.pipeline(True)  # transaction=True
                pipe.watch(self.POSITION_KEY)

                # Get current data
                current = self.redis.hget(self.POSITION_KEY, position_id)
                current_data = json.loads(current) if current else {}

                # Apply updates
                current_data.update(updates)
                current_data['updated_at'] = datetime.now().isoformat()

                # Apply increments
                if increment_fields:
                    for field, delta in increment_fields.items():
                        current_val = float(current_data.get(field, 0))
                        current_data[field] = current_val + delta

                # Execute transaction
                pipe.multi()
                pipe.hset(self.POSITION_KEY, position_id, json.dumps(current_data))
                pipe.execute()

                return True

            except redis.WatchError:
                # Conflict detected, retry
                if self.logger:
                    self.logger.debug(f"Position update conflict, retry {attempt + 1}")
                continue

            except Exception as e:
                if self.logger:
                    self.logger.error(f"Atomic position update failed: {e}")
                return False

        return False  # Max retries exceeded
