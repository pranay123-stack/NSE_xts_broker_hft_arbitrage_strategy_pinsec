-- ============================================================================
-- POSITIONS TABLE
-- ============================================================================
-- Stores arbitrage positions (3-leg strategy)
-- Based on: position_repository.py and persisted_position.py

CREATE TABLE IF NOT EXISTS positions (
    -- Primary key (TimescaleDB hypertable uses entry_timestamp for partitioning)
    id SERIAL,

    -- Position identification
    signal_id VARCHAR(64) NOT NULL UNIQUE,
    strategy VARCHAR(16) NOT NULL,          -- ARB1, ARB2
    strike INTEGER NOT NULL,

    -- Entry details
    entry_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    entry_spread DECIMAL(12, 4) NOT NULL,
    entry_call_price DECIMAL(12, 4) NOT NULL,
    entry_put_price DECIMAL(12, 4) NOT NULL,
    entry_fut_price DECIMAL(12, 4) NOT NULL,
    lot_size INTEGER NOT NULL,
    entry_order_ids JSONB,                  -- {call: order_id, put: order_id, fut: order_id}

    -- Exit details (nullable until position closed)
    exit_timestamp TIMESTAMPTZ,
    exit_spread DECIMAL(12, 4),
    exit_call_price DECIMAL(12, 4),
    exit_put_price DECIMAL(12, 4),
    exit_fut_price DECIMAL(12, 4),
    exit_order_ids JSONB,

    -- P&L and status
    realized_pnl DECIMAL(12, 4),
    exit_reason VARCHAR(32),                -- TARGET, STOP_LOSS, TIMEOUT, MANUAL
    status VARCHAR(16) NOT NULL DEFAULT 'OPEN',  -- OPEN, CLOSED

    -- Metadata
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    PRIMARY KEY (id, entry_timestamp)
);

-- Convert to TimescaleDB hypertable (time-series optimized)
SELECT create_hypertable('positions', 'entry_timestamp',
    if_not_exists => TRUE,
    migrate_data => TRUE
);

-- Add compression policy (compress data older than 7 days)
SELECT add_compression_policy('positions', INTERVAL '7 days', if_not_exists => TRUE);

COMMENT ON TABLE positions IS 'Arbitrage positions - 3-leg strategy (call, put, futures)';
COMMENT ON COLUMN positions.signal_id IS 'Unique position identifier from strategy';
COMMENT ON COLUMN positions.strategy IS 'ARB1 (buy synthetic) or ARB2 (sell synthetic)';
COMMENT ON COLUMN positions.entry_order_ids IS 'JSON: {call: order_id, put: order_id, fut: order_id}';
