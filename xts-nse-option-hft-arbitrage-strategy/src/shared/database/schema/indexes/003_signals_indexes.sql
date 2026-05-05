-- ============================================================================
-- SIGNALS INDEXES
-- ============================================================================
-- Optimized for HFT query patterns based on signal_repository.py

-- Signal ID lookup (unique constraint already creates index)
-- CREATE UNIQUE INDEX IF NOT EXISTS idx_signals_signal_id ON signals(signal_id);

-- Strategy filter
CREATE INDEX IF NOT EXISTS idx_signals_strategy ON signals(strategy);

-- Decision filter (for ENTER/EXIT queries)
CREATE INDEX IF NOT EXISTS idx_signals_decision ON signals(decision);

-- Status filter (pending signals)
CREATE INDEX IF NOT EXISTS idx_signals_status ON signals(status)
    WHERE status = 'PENDING';

-- Composite for strategy + date queries
CREATE INDEX IF NOT EXISTS idx_signals_strategy_created_at ON signals(strategy, created_at DESC);

-- Composite for decision + date queries
CREATE INDEX IF NOT EXISTS idx_signals_decision_created_at ON signals(decision, created_at DESC);

COMMENT ON INDEX idx_signals_strategy_created_at IS 'Composite for get_signals_by_strategy()';
COMMENT ON INDEX idx_signals_decision_created_at IS 'Composite for get_signals_by_decision()';
