-- ============================================================================
-- XTS HFT SYSTEM - DATABASE SCHEMA INITIALIZATION
-- ============================================================================
-- Master script to initialize complete database schema
--
-- USAGE:
--   psql -U trading_user -d trading_state -f init_schema.sql
--
-- REQUIREMENTS:
--   - TimescaleDB extension installed
--   - Database 'trading_state' exists
--   - User 'trading_user' has appropriate permissions
-- ============================================================================

-- Enable TimescaleDB extension
CREATE EXTENSION IF NOT EXISTS timescaledb;

-- ============================================================================
-- 1. TABLES
-- ============================================================================

-- POSITIONS TABLE
CREATE TABLE IF NOT EXISTS positions (
    id SERIAL,
    signal_id VARCHAR(64) NOT NULL UNIQUE,
    strategy VARCHAR(16) NOT NULL,
    strike INTEGER NOT NULL,
    entry_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    entry_spread DECIMAL(12, 4) NOT NULL,
    entry_call_price DECIMAL(12, 4) NOT NULL,
    entry_put_price DECIMAL(12, 4) NOT NULL,
    entry_fut_price DECIMAL(12, 4) NOT NULL,
    lot_size INTEGER NOT NULL,
    entry_order_ids JSONB,
    exit_timestamp TIMESTAMPTZ,
    exit_spread DECIMAL(12, 4),
    exit_call_price DECIMAL(12, 4),
    exit_put_price DECIMAL(12, 4),
    exit_fut_price DECIMAL(12, 4),
    exit_order_ids JSONB,
    realized_pnl DECIMAL(12, 4),
    exit_reason VARCHAR(32),
    status VARCHAR(16) NOT NULL DEFAULT 'OPEN',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (id, entry_timestamp)
);

SELECT create_hypertable('positions', 'entry_timestamp',
    if_not_exists => TRUE, migrate_data => TRUE);

-- ORDERS TABLE
CREATE TABLE IF NOT EXISTS orders (
    id SERIAL,
    order_id VARCHAR(64) NOT NULL,
    broker_order_id VARCHAR(64),
    signal_id VARCHAR(64) NOT NULL,
    symbol VARCHAR(64) NOT NULL,
    exchange_segment VARCHAR(16) NOT NULL,
    order_type VARCHAR(16) NOT NULL,
    side VARCHAR(8) NOT NULL,
    quantity INTEGER NOT NULL,
    price DECIMAL(12, 4),
    status VARCHAR(16) NOT NULL DEFAULT 'NEW',
    filled_quantity INTEGER DEFAULT 0,
    average_price DECIMAL(12, 4),
    strategy VARCHAR(16) DEFAULT 'ARB1',
    leg_type VARCHAR(16),
    leg_index INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    filled_at TIMESTAMPTZ,
    submission_latency_us INTEGER,
    fill_latency_us INTEGER,
    slippage DECIMAL(12, 4),
    PRIMARY KEY (id, created_at)
);

SELECT create_hypertable('orders', 'created_at',
    if_not_exists => TRUE, migrate_data => TRUE);

-- SIGNALS TABLE
CREATE TABLE IF NOT EXISTS signals (
    id SERIAL,
    signal_id VARCHAR(64) NOT NULL UNIQUE,
    signal_type VARCHAR(16) NOT NULL,
    strategy VARCHAR(16) NOT NULL,
    strike INTEGER NOT NULL,
    call_ltp DECIMAL(12, 4),
    put_ltp DECIMAL(12, 4),
    fut_ltp DECIMAL(12, 4),
    spread DECIMAL(12, 4),
    decision VARCHAR(16) DEFAULT 'HOLD',
    reason TEXT,
    status VARCHAR(16) DEFAULT 'PENDING',
    oms_status VARCHAR(32),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_at TIMESTAMPTZ,
    PRIMARY KEY (id, created_at)
);

SELECT create_hypertable('signals', 'created_at',
    if_not_exists => TRUE, migrate_data => TRUE);

-- ============================================================================
-- 2. INDEXES
-- ============================================================================

-- Positions indexes
CREATE INDEX IF NOT EXISTS idx_positions_status ON positions(status) WHERE status = 'OPEN';
CREATE INDEX IF NOT EXISTS idx_positions_strategy ON positions(strategy);
CREATE INDEX IF NOT EXISTS idx_positions_strategy_status ON positions(strategy, status);
CREATE INDEX IF NOT EXISTS idx_positions_exit_timestamp ON positions(exit_timestamp) WHERE exit_timestamp IS NOT NULL;

-- Orders indexes
CREATE INDEX IF NOT EXISTS idx_orders_order_id ON orders(order_id);
CREATE INDEX IF NOT EXISTS idx_orders_broker_order_id ON orders(broker_order_id) WHERE broker_order_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_orders_signal_id ON orders(signal_id);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_orders_filled_at ON orders(filled_at) WHERE filled_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_orders_status_filled_at ON orders(status, filled_at) WHERE status = 'FILLED';

-- Signals indexes
CREATE INDEX IF NOT EXISTS idx_signals_strategy ON signals(strategy);
CREATE INDEX IF NOT EXISTS idx_signals_decision ON signals(decision);
CREATE INDEX IF NOT EXISTS idx_signals_status ON signals(status) WHERE status = 'PENDING';
CREATE INDEX IF NOT EXISTS idx_signals_strategy_created_at ON signals(strategy, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_signals_decision_created_at ON signals(decision, created_at DESC);

-- ============================================================================
-- 3. MATERIALIZED VIEW
-- ============================================================================

DROP MATERIALIZED VIEW IF EXISTS daily_pnl_summary;

CREATE MATERIALIZED VIEW daily_pnl_summary AS
SELECT
    DATE(exit_timestamp) as trade_date,
    strategy,
    COUNT(*) as total_trades,
    SUM(CASE WHEN realized_pnl > 0 THEN 1 ELSE 0 END) as winning_trades,
    SUM(CASE WHEN realized_pnl < 0 THEN 1 ELSE 0 END) as losing_trades,
    COALESCE(SUM(realized_pnl), 0) as total_pnl,
    COALESCE(AVG(realized_pnl), 0) as avg_pnl,
    COALESCE(MAX(realized_pnl), 0) as max_profit,
    COALESCE(MIN(realized_pnl), 0) as max_loss,
    COALESCE(STDDEV(realized_pnl), 0) as pnl_stddev,
    COALESCE(AVG(EXTRACT(EPOCH FROM (exit_timestamp - entry_timestamp))), 0) as avg_holding_time_seconds
FROM positions
WHERE status = 'CLOSED' AND exit_timestamp IS NOT NULL
GROUP BY DATE(exit_timestamp), strategy
ORDER BY trade_date DESC, strategy;

CREATE UNIQUE INDEX IF NOT EXISTS idx_daily_pnl_summary_unique ON daily_pnl_summary(trade_date, strategy);
CREATE INDEX IF NOT EXISTS idx_daily_pnl_summary_date ON daily_pnl_summary(trade_date);
CREATE INDEX IF NOT EXISTS idx_daily_pnl_summary_strategy ON daily_pnl_summary(strategy);

-- ============================================================================
-- 4. FUNCTIONS & TRIGGERS
-- ============================================================================

-- Update timestamp function
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Triggers
DROP TRIGGER IF EXISTS positions_updated_at ON positions;
CREATE TRIGGER positions_updated_at
    BEFORE UPDATE ON positions
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

DROP TRIGGER IF EXISTS orders_updated_at ON orders;
CREATE TRIGGER orders_updated_at
    BEFORE UPDATE ON orders
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Utility functions
CREATE OR REPLACE FUNCTION calculate_win_rate(p_start_date DATE, p_end_date DATE, p_strategy VARCHAR DEFAULT NULL)
RETURNS DECIMAL AS $$
DECLARE v_win_rate DECIMAL;
BEGIN
    SELECT CASE WHEN SUM(total_trades) > 0 THEN (SUM(winning_trades)::DECIMAL / SUM(total_trades)) * 100 ELSE 0 END
    INTO v_win_rate FROM daily_pnl_summary
    WHERE trade_date BETWEEN p_start_date AND p_end_date AND (p_strategy IS NULL OR strategy = p_strategy);
    RETURN COALESCE(v_win_rate, 0);
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION calculate_cumulative_pnl(p_start_date DATE, p_end_date DATE, p_strategy VARCHAR DEFAULT NULL)
RETURNS DECIMAL AS $$
DECLARE v_pnl DECIMAL;
BEGIN
    SELECT COALESCE(SUM(total_pnl), 0) INTO v_pnl FROM daily_pnl_summary
    WHERE trade_date BETWEEN p_start_date AND p_end_date AND (p_strategy IS NULL OR strategy = p_strategy);
    RETURN v_pnl;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION refresh_pnl_summary() RETURNS VOID AS $$
BEGIN REFRESH MATERIALIZED VIEW CONCURRENTLY daily_pnl_summary; END;
$$ LANGUAGE plpgsql;

-- ============================================================================
-- 5. COMPRESSION POLICIES (TimescaleDB)
-- ============================================================================

SELECT add_compression_policy('positions', INTERVAL '7 days', if_not_exists => TRUE);
SELECT add_compression_policy('orders', INTERVAL '7 days', if_not_exists => TRUE);
SELECT add_compression_policy('signals', INTERVAL '7 days', if_not_exists => TRUE);

-- ============================================================================
-- SCHEMA INITIALIZED SUCCESSFULLY
-- ============================================================================
