-- ============================================================================
-- POSITIONS INDEXES
-- ============================================================================
-- Optimized for HFT query patterns based on position_repository.py

-- Primary lookup by signal_id (unique constraint already creates index)
-- CREATE UNIQUE INDEX IF NOT EXISTS idx_positions_signal_id ON positions(signal_id);

-- Status filter (open positions query)
CREATE INDEX IF NOT EXISTS idx_positions_status ON positions(status)
    WHERE status = 'OPEN';

-- Strategy filter
CREATE INDEX IF NOT EXISTS idx_positions_strategy ON positions(strategy);

-- Composite index for strategy + status queries
CREATE INDEX IF NOT EXISTS idx_positions_strategy_status ON positions(strategy, status);

-- Exit timestamp for closed positions queries (sargable range)
CREATE INDEX IF NOT EXISTS idx_positions_exit_timestamp ON positions(exit_timestamp)
    WHERE exit_timestamp IS NOT NULL;

-- Entry timestamp already indexed by TimescaleDB hypertable

COMMENT ON INDEX idx_positions_status IS 'Partial index for open positions lookup';
COMMENT ON INDEX idx_positions_strategy_status IS 'Composite for get_positions_by_strategy()';
