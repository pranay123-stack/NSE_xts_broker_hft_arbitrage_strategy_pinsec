-- ============================================================================
-- SIGNALS TABLE
-- ============================================================================
-- Complete history of all strategy signals generated
-- Based on: signal_repository.py and persisted_signal.py

CREATE TABLE IF NOT EXISTS signals (
    -- Primary key
    id SERIAL,

    -- Signal identification
    signal_id VARCHAR(64) NOT NULL UNIQUE,
    signal_type VARCHAR(16) NOT NULL,       -- ENTRY, EXIT
    strategy VARCHAR(16) NOT NULL,          -- ARB1, ARB2
    strike INTEGER NOT NULL,

    -- Market data at signal time
    call_ltp DECIMAL(12, 4),
    put_ltp DECIMAL(12, 4),
    fut_ltp DECIMAL(12, 4),
    spread DECIMAL(12, 4),

    -- Decision
    decision VARCHAR(16) DEFAULT 'HOLD',    -- ENTER, EXIT, HOLD, REJECT
    reason TEXT,                            -- Why this decision?

    -- Execution status
    status VARCHAR(16) DEFAULT 'PENDING',   -- PENDING, FILLED, REJECTED, TIMEOUT
    oms_status VARCHAR(32),                 -- OMS confirmation

    -- Timestamps
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_at TIMESTAMPTZ,

    PRIMARY KEY (id, created_at)
);

-- Convert to TimescaleDB hypertable
SELECT create_hypertable('signals', 'created_at',
    if_not_exists => TRUE,
    migrate_data => TRUE
);

-- Add compression policy
SELECT add_compression_policy('signals', INTERVAL '7 days', if_not_exists => TRUE);

COMMENT ON TABLE signals IS 'Strategy signal history - entry/exit decisions';
COMMENT ON COLUMN signals.spread IS 'Arbitrage spread at signal time';
COMMENT ON COLUMN signals.decision IS 'Strategy decision: ENTER, EXIT, HOLD, REJECT';
