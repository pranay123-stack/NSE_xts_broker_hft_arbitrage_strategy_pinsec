-- ============================================================================
-- ORDERS INDEXES
-- ============================================================================
-- Optimized for HFT query patterns based on order_repository.py

-- Internal order ID lookup
CREATE INDEX IF NOT EXISTS idx_orders_order_id ON orders(order_id);

-- Broker order ID lookup (for status updates)
CREATE INDEX IF NOT EXISTS idx_orders_broker_order_id ON orders(broker_order_id)
    WHERE broker_order_id IS NOT NULL;

-- Signal ID for position orders
CREATE INDEX IF NOT EXISTS idx_orders_signal_id ON orders(signal_id);

-- Status filter (pending orders)
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);

-- Filled orders by date (sargable range)
CREATE INDEX IF NOT EXISTS idx_orders_filled_at ON orders(filled_at)
    WHERE filled_at IS NOT NULL;

-- Composite for filled orders query
CREATE INDEX IF NOT EXISTS idx_orders_status_filled_at ON orders(status, filled_at)
    WHERE status = 'FILLED';

COMMENT ON INDEX idx_orders_broker_order_id IS 'Partial index for XTS order ID lookup';
COMMENT ON INDEX idx_orders_status_filled_at IS 'Composite for get_filled_orders_by_date()';
