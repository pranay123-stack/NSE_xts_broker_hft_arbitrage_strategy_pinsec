-- ============================================================================
-- ORDERS TABLE
-- ============================================================================
-- Complete audit trail of all orders placed
-- Based on: order_repository.py and persisted_order.py

CREATE TABLE IF NOT EXISTS orders (
    -- Primary key
    id SERIAL,

    -- Order identification
    order_id VARCHAR(64) NOT NULL,
    broker_order_id VARCHAR(64),            -- XTS broker order ID
    signal_id VARCHAR(64) NOT NULL,         -- Associated position

    -- Order details
    symbol VARCHAR(64) NOT NULL,
    exchange_segment VARCHAR(16) NOT NULL,  -- NSEFO, NSECM
    order_type VARCHAR(16) NOT NULL,        -- LIMIT, MARKET
    side VARCHAR(8) NOT NULL,               -- BUY, SELL
    quantity INTEGER NOT NULL,
    price DECIMAL(12, 4),

    -- Execution details
    status VARCHAR(16) NOT NULL DEFAULT 'NEW',  -- NEW, FILLED, REJECTED, CANCELLED, PARTIAL
    filled_quantity INTEGER DEFAULT 0,
    average_price DECIMAL(12, 4),

    -- Metadata
    strategy VARCHAR(16) DEFAULT 'ARB1',    -- ARB1, ARB2
    leg_type VARCHAR(16),                   -- CALL, PUT, FUTURES
    leg_index INTEGER,                      -- 0, 1, 2

    -- Timestamps
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    filled_at TIMESTAMPTZ,

    -- Execution metrics (HFT analysis)
    submission_latency_us INTEGER,          -- Time to submit (microseconds)
    fill_latency_us INTEGER,                -- Time to fill (microseconds)
    slippage DECIMAL(12, 4),                -- Price slippage

    PRIMARY KEY (id, created_at)
);

-- Convert to TimescaleDB hypertable
SELECT create_hypertable('orders', 'created_at',
    if_not_exists => TRUE,
    migrate_data => TRUE
);

-- Add compression policy
SELECT add_compression_policy('orders', INTERVAL '7 days', if_not_exists => TRUE);

COMMENT ON TABLE orders IS 'Complete order audit trail with HFT metrics';
COMMENT ON COLUMN orders.submission_latency_us IS 'Time to submit order in microseconds';
COMMENT ON COLUMN orders.fill_latency_us IS 'Time to fill order in microseconds';
COMMENT ON COLUMN orders.slippage IS 'Price slippage from expected to actual fill price';
