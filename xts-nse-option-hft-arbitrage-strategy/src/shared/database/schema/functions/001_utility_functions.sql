-- ============================================================================
-- UTILITY FUNCTIONS
-- ============================================================================
-- Common utility functions for HFT system

-- Function to update timestamps
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Trigger for positions table
DROP TRIGGER IF EXISTS positions_updated_at ON positions;
CREATE TRIGGER positions_updated_at
    BEFORE UPDATE ON positions
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Trigger for orders table
DROP TRIGGER IF EXISTS orders_updated_at ON orders;
CREATE TRIGGER orders_updated_at
    BEFORE UPDATE ON orders
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Function to calculate win rate
CREATE OR REPLACE FUNCTION calculate_win_rate(
    p_start_date DATE,
    p_end_date DATE,
    p_strategy VARCHAR DEFAULT NULL
)
RETURNS DECIMAL AS $$
DECLARE
    v_win_rate DECIMAL;
BEGIN
    SELECT
        CASE WHEN SUM(total_trades) > 0
             THEN (SUM(winning_trades)::DECIMAL / SUM(total_trades)) * 100
             ELSE 0
        END INTO v_win_rate
    FROM daily_pnl_summary
    WHERE trade_date BETWEEN p_start_date AND p_end_date
      AND (p_strategy IS NULL OR strategy = p_strategy);

    RETURN COALESCE(v_win_rate, 0);
END;
$$ LANGUAGE plpgsql;

-- Function to get cumulative P&L
CREATE OR REPLACE FUNCTION calculate_cumulative_pnl(
    p_start_date DATE,
    p_end_date DATE,
    p_strategy VARCHAR DEFAULT NULL
)
RETURNS DECIMAL AS $$
DECLARE
    v_pnl DECIMAL;
BEGIN
    SELECT COALESCE(SUM(total_pnl), 0) INTO v_pnl
    FROM daily_pnl_summary
    WHERE trade_date BETWEEN p_start_date AND p_end_date
      AND (p_strategy IS NULL OR strategy = p_strategy);

    RETURN v_pnl;
END;
$$ LANGUAGE plpgsql;

-- Function to refresh P&L summary (scheduled job)
CREATE OR REPLACE FUNCTION refresh_pnl_summary()
RETURNS VOID AS $$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY daily_pnl_summary;
END;
$$ LANGUAGE plpgsql;

COMMENT ON FUNCTION calculate_win_rate IS 'Calculate win rate percentage for date range';
COMMENT ON FUNCTION calculate_cumulative_pnl IS 'Calculate cumulative P&L for date range';
COMMENT ON FUNCTION refresh_pnl_summary IS 'Refresh daily_pnl_summary materialized view';
