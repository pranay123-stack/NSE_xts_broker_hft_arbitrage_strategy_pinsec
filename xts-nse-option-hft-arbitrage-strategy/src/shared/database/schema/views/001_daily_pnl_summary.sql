-- ============================================================================
-- DAILY P&L SUMMARY MATERIALIZED VIEW
-- ============================================================================
-- Aggregated P&L statistics for trading days
-- Based on: pnl_repository.py and pnl_summary.py

-- Drop existing view if needed
DROP MATERIALIZED VIEW IF EXISTS daily_pnl_summary;

-- Create materialized view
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
    COALESCE(AVG(
        EXTRACT(EPOCH FROM (exit_timestamp - entry_timestamp))
    ), 0) as avg_holding_time_seconds
FROM positions
WHERE status = 'CLOSED' AND exit_timestamp IS NOT NULL
GROUP BY DATE(exit_timestamp), strategy
ORDER BY trade_date DESC, strategy;

-- Create unique index for CONCURRENTLY refresh
CREATE UNIQUE INDEX IF NOT EXISTS idx_daily_pnl_summary_unique
ON daily_pnl_summary(trade_date, strategy);

-- Additional indexes for faster queries
CREATE INDEX IF NOT EXISTS idx_daily_pnl_summary_date
ON daily_pnl_summary(trade_date);

CREATE INDEX IF NOT EXISTS idx_daily_pnl_summary_strategy
ON daily_pnl_summary(strategy);

COMMENT ON MATERIALIZED VIEW daily_pnl_summary IS
'Pre-aggregated daily P&L statistics per strategy. Refresh with: REFRESH MATERIALIZED VIEW CONCURRENTLY daily_pnl_summary';
