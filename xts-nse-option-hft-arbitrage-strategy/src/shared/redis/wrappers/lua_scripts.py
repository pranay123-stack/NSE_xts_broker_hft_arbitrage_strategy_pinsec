"""
Lua Scripts - Atomic Redis operations for HFT
==============================================

Benefits:
- Single round-trip for complex operations
- Atomic execution (no race conditions)
- Server-side logic reduces network overhead

Scripts are loaded once and cached by Redis using SHA.
"""

import redis
from typing import Dict, Any, Optional, List, Tuple


class LuaScripts:
    """Pre-compiled Lua scripts for atomic HFT operations."""

    # ============================================================
    # MULTILEG ATOMIC OPERATIONS
    # ============================================================

    # Atomically update multileg status and all leg statuses
    MULTILEG_UPDATE_STATUS = """
    local multileg_key = KEYS[1]
    local new_status = ARGV[1]
    local leg_status = ARGV[2]
    local timestamp = ARGV[3]

    -- Update multileg status
    redis.call('HSET', multileg_key, 'status', new_status, 'updated_at', timestamp)

    -- Update all legs (leg keys passed as remaining KEYS)
    for i = 2, #KEYS do
        redis.call('HSET', KEYS[i], 'status', leg_status, 'updated_at', timestamp)
    end

    return 1
    """

    # Atomic claim + execute marking
    CLAIM_AND_EXECUTE = """
    local stream = KEYS[1]
    local group = ARGV[1]
    local consumer = ARGV[2]
    local message_id = ARGV[3]
    local order_key = KEYS[2]
    local timestamp = ARGV[4]

    -- Claim the message
    local claimed = redis.call('XCLAIM', stream, group, consumer, 0, message_id)

    if #claimed > 0 then
        -- Mark order as executing
        redis.call('HSET', order_key, 'status', 'EXECUTING', 'executing_at', timestamp)
        redis.call('SET', 'executing:' .. ARGV[5], timestamp, 'EX', 60)
        return claimed
    end

    return nil
    """

    # Atomic position update with running total
    POSITION_UPDATE_ATOMIC = """
    local position_key = KEYS[1]
    local quantity_delta = tonumber(ARGV[1])
    local price = tonumber(ARGV[2])
    local side = ARGV[3]
    local timestamp = ARGV[4]

    -- Get current position
    local current_qty = tonumber(redis.call('HGET', position_key, 'quantity') or 0)
    local current_avg = tonumber(redis.call('HGET', position_key, 'avg_price') or 0)

    -- Calculate new position
    local new_qty
    local new_avg

    if side == 'BUY' then
        new_qty = current_qty + quantity_delta
        -- Weighted average for buys
        if new_qty > 0 then
            new_avg = ((current_qty * current_avg) + (quantity_delta * price)) / new_qty
        else
            new_avg = price
        end
    else
        new_qty = current_qty - quantity_delta
        new_avg = current_avg  -- Sell doesn't change avg price
    end

    -- Update position
    redis.call('HMSET', position_key,
        'quantity', new_qty,
        'avg_price', new_avg,
        'last_price', price,
        'updated_at', timestamp
    )

    return {new_qty, new_avg}
    """

    # Atomic risk check and approve/reject
    RISK_CHECK_ATOMIC = """
    local order_key = KEYS[1]
    local position_key = KEYS[2]
    local max_position = tonumber(ARGV[1])
    local max_order_qty = tonumber(ARGV[2])
    local order_qty = tonumber(ARGV[3])
    local side = ARGV[4]
    local timestamp = ARGV[5]

    -- Get current position
    local current_qty = tonumber(redis.call('HGET', position_key, 'quantity') or 0)

    -- Calculate resulting position
    local resulting_qty
    if side == 'BUY' then
        resulting_qty = current_qty + order_qty
    else
        resulting_qty = current_qty - order_qty
    end

    -- Check limits
    local approved = true
    local reason = ''

    if order_qty > max_order_qty then
        approved = false
        reason = 'Order quantity ' .. order_qty .. ' exceeds max ' .. max_order_qty
    elseif math.abs(resulting_qty) > max_position then
        approved = false
        reason = 'Resulting position ' .. resulting_qty .. ' exceeds max ' .. max_position
    end

    -- Update order status
    if approved then
        redis.call('HSET', order_key, 'status', 'RISK_APPROVED', 'risk_checked_at', timestamp)
    else
        redis.call('HSET', order_key, 'status', 'RISK_REJECTED', 'rejection_reason', reason, 'risk_checked_at', timestamp)
    end

    return {approved and 1 or 0, reason}
    """

    # Atomic multileg risk check
    MULTILEG_RISK_CHECK = """
    local multileg_key = KEYS[1]
    local max_aggregate_position = tonumber(ARGV[1])
    local max_leg_qty = tonumber(ARGV[2])
    local timestamp = ARGV[3]
    local num_legs = tonumber(ARGV[4])

    local total_qty = 0
    local rejections = {}

    -- Check each leg (leg data passed in pairs: qty, side)
    for i = 5, #ARGV, 3 do
        local leg_id = ARGV[i]
        local qty = tonumber(ARGV[i+1])
        local side = ARGV[i+2]

        -- Per-leg check
        if qty > max_leg_qty then
            table.insert(rejections, leg_id .. ':Leg quantity exceeds max')
        end

        total_qty = total_qty + qty
    end

    -- Aggregate check
    if total_qty > max_aggregate_position then
        -- All legs fail
        for i = 5, #ARGV, 3 do
            local leg_id = ARGV[i]
            table.insert(rejections, leg_id .. ':Aggregate position exceeds max')
        end
    end

    -- Update status
    if #rejections == 0 then
        redis.call('HSET', multileg_key, 'status', 'RISK_APPROVED', 'risk_checked_at', timestamp)
        return {1, ''}
    else
        redis.call('HSET', multileg_key, 'status', 'RISK_REJECTED', 'risk_checked_at', timestamp)
        return {0, table.concat(rejections, ';')}
    end
    """

    # ============================================================
    # STREAM OPERATIONS
    # ============================================================

    # Atomic publish with dedup check
    PUBLISH_WITH_DEDUP = """
    local stream = KEYS[1]
    local dedup_key = KEYS[2]
    local dedup_id = ARGV[1]
    local maxlen = tonumber(ARGV[2])
    local ttl = tonumber(ARGV[3])

    -- Check if already published
    if redis.call('EXISTS', dedup_key) == 1 then
        return nil  -- Duplicate
    end

    -- Mark as published
    redis.call('SET', dedup_key, '1', 'EX', ttl)

    -- Publish to stream (data fields start at ARGV[4])
    local data = {}
    for i = 4, #ARGV, 2 do
        table.insert(data, ARGV[i])
        table.insert(data, ARGV[i+1])
    end

    return redis.call('XADD', stream, 'MAXLEN', '~', maxlen, '*', unpack(data))
    """

    # Batch ACK with cleanup
    BATCH_ACK_AND_CLEANUP = """
    local stream = KEYS[1]
    local group = ARGV[1]
    local acked = 0

    -- ACK all message IDs (starting at ARGV[2])
    for i = 2, #ARGV do
        local result = redis.call('XACK', stream, group, ARGV[i])
        acked = acked + result
    end

    return acked
    """

    # ============================================================
    # CACHE OPERATIONS
    # ============================================================

    # Atomic tick update with staleness check
    TICK_UPDATE_IF_NEWER = """
    local tick_key = KEYS[1]
    local new_timestamp = tonumber(ARGV[1])
    local ltp = ARGV[2]
    local bid = ARGV[3]
    local ask = ARGV[4]
    local volume = ARGV[5]

    -- Get current timestamp
    local current_ts = tonumber(redis.call('HGET', tick_key, 'timestamp') or 0)

    -- Only update if newer
    if new_timestamp > current_ts then
        redis.call('HMSET', tick_key,
            'timestamp', new_timestamp,
            'ltp', ltp,
            'bid', bid,
            'ask', ask,
            'volume', volume
        )
        return 1
    end

    return 0  -- Stale tick ignored
    """

    # Atomic multileg legs update - prevents race conditions
    # Reads current state, applies updates, saves back in single atomic operation
    MULTILEG_UPDATE_LEGS_ATOMIC = """
    local multileg_key = KEYS[1]
    local timestamp = ARGV[1]
    local num_updates = tonumber(ARGV[2])

    -- Get current multileg data
    local multileg_json = redis.call('HGET', 'multileg:active', multileg_key)
    if not multileg_json then
        return {0, 'Multileg not found'}
    end

    local multileg = cjson.decode(multileg_json)
    local legs = multileg['legs'] or {}

    -- Apply leg updates (passed as: leg_id, field, value triplets starting at ARGV[3])
    local idx = 3
    for i = 1, num_updates do
        local leg_id = ARGV[idx]
        local field = ARGV[idx + 1]
        local value = ARGV[idx + 2]
        idx = idx + 3

        -- Find leg and update
        for j, leg in ipairs(legs) do
            if leg['leg_id'] == leg_id then
                leg[field] = value
                break
            end
        end
    end

    -- Update timestamp
    multileg['updated_at'] = timestamp

    -- Save back atomically
    redis.call('HSET', 'multileg:active', multileg_key, cjson.encode(multileg))

    return {1, ''}
    """

    # Atomic state transition with validation
    MULTILEG_TRANSITION_STATE = """
    local multileg_key = KEYS[1]
    local expected_state = ARGV[1]
    local new_state = ARGV[2]
    local timestamp = ARGV[3]

    -- Get current state
    local multileg_json = redis.call('HGET', 'multileg:active', multileg_key)
    if not multileg_json then
        return {0, 'Multileg not found'}
    end

    local multileg = cjson.decode(multileg_json)

    -- Validate expected state (prevents race condition)
    if multileg['state'] ~= expected_state then
        return {0, 'State mismatch: expected ' .. expected_state .. ' got ' .. (multileg['state'] or 'nil')}
    end

    -- Transition
    multileg['state'] = new_state
    multileg['updated_at'] = timestamp
    multileg['state_history'] = multileg['state_history'] or {}
    table.insert(multileg['state_history'], {state = new_state, at = timestamp})

    -- Save back
    redis.call('HSET', 'multileg:active', multileg_key, cjson.encode(multileg))

    return {1, ''}
    """

    def __init__(self, client: redis.Redis, logger=None):
        self.redis = client
        self.logger = logger
        self._scripts: Dict[str, Any] = {}
        self._load_scripts()

    def _load_scripts(self) -> None:
        """Load and cache all Lua scripts."""
        scripts = {
            'multileg_update_status': self.MULTILEG_UPDATE_STATUS,
            'claim_and_execute': self.CLAIM_AND_EXECUTE,
            'position_update': self.POSITION_UPDATE_ATOMIC,
            'risk_check': self.RISK_CHECK_ATOMIC,
            'multileg_risk_check': self.MULTILEG_RISK_CHECK,
            'publish_dedup': self.PUBLISH_WITH_DEDUP,
            'batch_ack': self.BATCH_ACK_AND_CLEANUP,
            'tick_update': self.TICK_UPDATE_IF_NEWER,
            'multileg_update_legs': self.MULTILEG_UPDATE_LEGS_ATOMIC,
            'multileg_transition': self.MULTILEG_TRANSITION_STATE,
        }

        for name, script in scripts.items():
            try:
                self._scripts[name] = self.redis.register_script(script)
                if self.logger:
                    self.logger.debug(f"Loaded Lua script: {name}")
            except Exception as e:
                if self.logger:
                    self.logger.error(f"Failed to load script {name}: {e}")

    # ============================================================
    # HIGH-LEVEL METHODS
    # ============================================================

    def update_multileg_status(
        self,
        multileg_id: str,
        new_status: str,
        leg_ids: List[str],
        leg_status: str,
    ) -> bool:
        """Atomically update multileg and all leg statuses."""
        keys = [f"multileg:{multileg_id}"] + [f"leg:{lid}" for lid in leg_ids]
        args = [new_status, leg_status, str(int(__import__('time').time() * 1000))]

        try:
            result = self._scripts['multileg_update_status'](keys=keys, args=args)
            return result == 1
        except Exception as e:
            if self.logger:
                self.logger.error(f"multileg_update_status failed: {e}")
            return False

    def atomic_position_update(
        self,
        instrument_id: int,
        quantity: int,
        price: float,
        side: str,
    ) -> Tuple[int, float]:
        """Atomically update position with running average calculation."""
        key = f"position:{instrument_id}"
        args = [str(quantity), str(price), side, str(int(__import__('time').time() * 1000))]

        try:
            result = self._scripts['position_update'](keys=[key], args=args)
            return (int(result[0]), float(result[1]))
        except Exception as e:
            if self.logger:
                self.logger.error(f"position_update failed: {e}")
            return (0, 0.0)

    def atomic_risk_check(
        self,
        order_id: str,
        instrument_id: int,
        quantity: int,
        side: str,
        max_position: int,
        max_order_qty: int,
    ) -> Tuple[bool, str]:
        """Atomically check risk and update order status."""
        keys = [f"order:{order_id}", f"position:{instrument_id}"]
        args = [
            str(max_position),
            str(max_order_qty),
            str(quantity),
            side,
            str(int(__import__('time').time() * 1000))
        ]

        try:
            result = self._scripts['risk_check'](keys=keys, args=args)
            return (result[0] == 1, result[1])
        except Exception as e:
            if self.logger:
                self.logger.error(f"risk_check failed: {e}")
            return (False, str(e))

    def atomic_tick_update(
        self,
        instrument_id: int,
        timestamp: int,
        ltp: float,
        bid: float,
        ask: float,
        volume: int,
    ) -> bool:
        """Update tick only if timestamp is newer (prevents out-of-order ticks)."""
        key = f"tick:latest:{instrument_id}"
        args = [str(timestamp), str(ltp), str(bid), str(ask), str(volume)]

        try:
            result = self._scripts['tick_update'](keys=[key], args=args)
            return result == 1
        except Exception as e:
            if self.logger:
                self.logger.error(f"tick_update failed: {e}")
            return False

    def batch_ack(self, stream: str, group: str, message_ids: List[str]) -> int:
        """Batch acknowledge messages in single call."""
        if not message_ids:
            return 0

        args = [group] + message_ids

        try:
            return self._scripts['batch_ack'](keys=[stream], args=args)
        except Exception as e:
            if self.logger:
                self.logger.error(f"batch_ack failed: {e}")
            return 0

    def atomic_multileg_update_legs(
        self,
        multileg_id: str,
        leg_updates: Dict[str, Dict[str, Any]],
    ) -> Tuple[bool, str]:
        """Atomically update multiple legs - prevents race conditions.

        Args:
            multileg_id: Multileg order ID
            leg_updates: Dict of leg_id -> {field: value} updates

        Returns:
            (success, error_message)
        """
        # Flatten updates to: leg_id, field, value triplets
        args = [
            str(int(__import__('time').time() * 1000)),
            str(len(leg_updates))
        ]

        for leg_id, updates in leg_updates.items():
            for field, value in updates.items():
                args.extend([leg_id, field, str(value)])

        try:
            result = self._scripts['multileg_update_legs'](
                keys=[multileg_id],
                args=args
            )
            return (result[0] == 1, result[1])
        except Exception as e:
            if self.logger:
                self.logger.error(f"atomic_multileg_update_legs failed: {e}")
            return (False, str(e))

    def atomic_multileg_transition(
        self,
        multileg_id: str,
        expected_state: str,
        new_state: str,
    ) -> Tuple[bool, str]:
        """Atomically transition multileg state with validation.

        Prevents race conditions by validating expected state before transition.

        Args:
            multileg_id: Multileg order ID
            expected_state: Expected current state
            new_state: New state to transition to

        Returns:
            (success, error_message)
        """
        args = [
            expected_state,
            new_state,
            str(int(__import__('time').time() * 1000))
        ]

        try:
            result = self._scripts['multileg_transition'](
                keys=[multileg_id],
                args=args
            )
            return (result[0] == 1, result[1])
        except Exception as e:
            if self.logger:
                self.logger.error(f"atomic_multileg_transition failed: {e}")
            return (False, str(e))

    def verify_scripts_loaded(self) -> Dict[str, bool]:
        """Verify all scripts are cached on Redis server.

        Call after Redis restart to ensure scripts are loaded.

        Returns:
            Dict of script_name -> is_loaded
        """
        results = {}
        for name, script in self._scripts.items():
            try:
                # Check if SHA exists on server
                sha = script.sha
                exists = self.redis.script_exists(sha)
                results[name] = exists[0] if exists else False

                if not results[name]:
                    # Reload script
                    self._scripts[name] = self.redis.register_script(
                        getattr(self, name.upper(), '')
                    )
                    if self.logger:
                        self.logger.info(f"Reloaded script: {name}")
            except Exception as e:
                results[name] = False
                if self.logger:
                    self.logger.error(f"Script verification failed for {name}: {e}")

        return results
