"""
Trading Data Manager
====================
Main facade for all database operations.

Provides simplified API for trading data persistence:
- Positions
- Orders
- Signals
- P&L queries

Usage:
    from src.shared.database import TradingDataManager

    # Initialize
    manager = TradingDataManager.from_config(logger)

    # Save position
    manager.save_position({
        'signal_id': 'SIG-001',
        'strategy': 'ARB1',
        'strike': 20000,
        'entry_spread': 5.0,
        'entry_prices': {'call': 100, 'put': 95, 'fut': 24500},
        'lot_size': 1
    })

    # Close position
    manager.close_position('SIG-001', {
        'exit_spread': 3.0,
        'exit_prices': {'call': 98, 'put': 93, 'fut': 24502},
        'realized_pnl': 2.0,
        'exit_reason': 'TARGET'
    })

    # Get P&L
    pnl = manager.get_daily_pnl(strategy='ARB1')
"""

from typing import Dict, List, Optional, Any
from datetime import date, datetime

from .connection import ConnectionPool
from .config import get_database_config
from .repositories import (
    PositionRepository,
    OrderRepository,
    SignalRepository,
    PnLRepository,
)
from .domain.models import (
    PersistedPosition,
    PersistedOrder,
    PersistedSignal,
    PnLSummary,
)
from .domain.validation import PersistenceValidator


class TradingDataManager:
    """
    Trading data persistence manager

    Simplified interface for all database operations.
    Acts as a facade over individual repositories.
    """

    def __init__(self, logger=None):
        """
        Initialize trading data manager

        Args:
            logger: Optional logger instance
        """
        self.logger = logger

        # Initialize repositories
        self.position_repo = PositionRepository(logger)
        self.order_repo = OrderRepository(logger)
        self.signal_repo = SignalRepository(logger)
        self.pnl_repo = PnLRepository(logger)

        # Initialize validator
        self.validator = PersistenceValidator()

    # ========================================================================
    # POSITION OPERATIONS
    # ========================================================================

    def save_position(self, position_data: Dict[str, Any]) -> bool:
        """
        Save position entry

        Args:
            position_data: Position data dict with keys:
                - signal_id: str
                - strategy: str (ARB1, ARB2)
                - strike: int
                - entry_spread: float
                - entry_prices: dict with 'call', 'put', 'fut'
                - lot_size: int
                - entry_order_ids: dict (optional)

        Returns:
            True if saved successfully
        """
        # Validate
        is_valid, error_msg = self.validator.validate_position_entry(position_data)
        if not is_valid:
            if self.logger:
                self.logger.error(f"Position validation failed: {error_msg}")
            return False

        # Create domain model
        position = PersistedPosition(
            signal_id=position_data['signal_id'],
            strategy=position_data['strategy'],
            strike=position_data['strike'],
            entry_timestamp=position_data.get('entry_timestamp', datetime.now()),
            entry_spread=position_data['entry_spread'],
            entry_call_price=position_data['entry_prices']['call'],
            entry_put_price=position_data['entry_prices']['put'],
            entry_fut_price=position_data['entry_prices']['fut'],
            lot_size=position_data['lot_size'],
            entry_order_ids=position_data.get('entry_order_ids'),
            status='OPEN'
        )

        return self.position_repo.save(position)

    def close_position(self, signal_id: str, exit_data: Dict[str, Any]) -> bool:
        """
        Close position with exit details

        Args:
            signal_id: Position signal ID
            exit_data: Exit data dict with keys:
                - exit_spread: float
                - exit_prices: dict with 'call', 'put', 'fut'
                - realized_pnl: float
                - exit_reason: str (optional)
                - exit_order_ids: dict (optional)

        Returns:
            True if closed successfully
        """
        # Validate
        is_valid, error_msg = self.validator.validate_position_exit(exit_data)
        if not is_valid:
            if self.logger:
                self.logger.error(f"Exit validation failed: {error_msg}")
            return False

        return self.position_repo.update_exit(signal_id, exit_data)

    def get_position(self, signal_id: str) -> Optional[PersistedPosition]:
        """Get position by signal ID"""
        return self.position_repo.get_by_signal_id(signal_id)

    def get_open_positions(self) -> List[PersistedPosition]:
        """Get all open positions"""
        return self.position_repo.get_open_positions()

    def get_daily_positions(self, trade_date: date = None) -> List[PersistedPosition]:
        """Get positions for a specific date"""
        if trade_date is None:
            trade_date = date.today()
        return self.position_repo.get_daily_positions(trade_date)

    def get_closed_positions(
        self,
        start_date: date,
        end_date: date
    ) -> List[PersistedPosition]:
        """Get closed positions in date range"""
        return self.position_repo.get_closed_positions_by_date_range(start_date, end_date)

    # ========================================================================
    # ORDER OPERATIONS
    # ========================================================================

    def save_order(self, order_data: Dict[str, Any]) -> bool:
        """
        Save order

        Args:
            order_data: Order data dict

        Returns:
            True if saved successfully
        """
        # Validate
        is_valid, error_msg = self.validator.validate_order(order_data)
        if not is_valid:
            if self.logger:
                self.logger.error(f"Order validation failed: {error_msg}")
            return False

        order = PersistedOrder(**order_data)
        return self.order_repo.save(order)

    def update_order_status(
        self,
        broker_order_id: str,
        status: str,
        filled_quantity: int = 0,
        average_price: float = None
    ) -> bool:
        """Update order status"""
        return self.order_repo.update_status(
            broker_order_id, status, filled_quantity, average_price
        )

    def get_orders_for_position(self, signal_id: str) -> List[PersistedOrder]:
        """Get all orders for a position"""
        return self.order_repo.get_by_signal_id(signal_id)

    def get_pending_orders(self) -> List[PersistedOrder]:
        """Get all pending orders"""
        return self.order_repo.get_pending_orders()

    # ========================================================================
    # SIGNAL OPERATIONS
    # ========================================================================

    def save_signal(self, signal_data: Dict[str, Any]) -> bool:
        """
        Save signal

        Args:
            signal_data: Signal data dict

        Returns:
            True if saved successfully
        """
        # Validate
        is_valid, error_msg = self.validator.validate_signal(signal_data)
        if not is_valid:
            if self.logger:
                self.logger.error(f"Signal validation failed: {error_msg}")
            return False

        signal = PersistedSignal(**signal_data)
        return self.signal_repo.save(signal)

    def update_signal_status(
        self,
        signal_id: str,
        status: str,
        oms_status: str = None
    ) -> bool:
        """Update signal status"""
        return self.signal_repo.update_status(signal_id, status, oms_status)

    def get_signal(self, signal_id: str) -> Optional[PersistedSignal]:
        """Get signal by ID"""
        return self.signal_repo.get_by_signal_id(signal_id)

    def get_daily_signals(self, trade_date: date = None) -> List[PersistedSignal]:
        """Get signals for a specific date"""
        if trade_date is None:
            trade_date = date.today()
        return self.signal_repo.get_daily_signals(trade_date)

    # ========================================================================
    # P&L OPERATIONS
    # ========================================================================

    def get_daily_pnl(
        self,
        trade_date: date = None,
        strategy: str = None
    ) -> Optional[Dict[str, Any]]:
        """
        Get daily P&L summary

        Args:
            trade_date: Date to query (default: today)
            strategy: Strategy filter (optional)

        Returns:
            P&L summary dict or None
        """
        if trade_date is None:
            trade_date = date.today()

        pnl = self.pnl_repo.get_daily_pnl(trade_date, strategy)
        return pnl.to_dict() if pnl else None

    def get_pnl_range(
        self,
        start_date: date,
        end_date: date,
        strategy: str = None
    ) -> List[Dict[str, Any]]:
        """Get P&L for date range"""
        summaries = self.pnl_repo.get_pnl_by_date_range(start_date, end_date, strategy)
        return [s.to_dict() for s in summaries]

    def get_cumulative_pnl(
        self,
        start_date: date,
        end_date: date,
        strategy: str = None
    ) -> float:
        """Get cumulative P&L for period"""
        return self.pnl_repo.get_cumulative_pnl(start_date, end_date, strategy)

    def get_win_rate(
        self,
        start_date: date,
        end_date: date,
        strategy: str = None
    ) -> float:
        """Get win rate for period"""
        return self.pnl_repo.get_win_rate(start_date, end_date, strategy)

    def refresh_pnl_view(self) -> bool:
        """Refresh the P&L materialized view"""
        return self.pnl_repo.refresh_materialized_view()

    # ========================================================================
    # HEALTH & UTILITIES
    # ========================================================================

    def is_available(self) -> bool:
        """Check if database is available"""
        try:
            pool = ConnectionPool.get_instance()
            return pool.health_check()
        except Exception:
            return False

    def get_stats(self) -> Dict[str, Any]:
        """Get database statistics"""
        try:
            pool = ConnectionPool.get_instance()
            return pool.get_stats()
        except Exception as e:
            return {'error': str(e)}

    @classmethod
    def from_config(cls, logger=None) -> 'TradingDataManager':
        """
        Create TradingDataManager from configuration

        Initializes connection pool from environment variables.

        Args:
            logger: Optional logger instance

        Returns:
            TradingDataManager instance
        """
        # Ensure connection pool is initialized
        config = get_database_config()
        ConnectionPool.get_instance(config.to_pool_config(), logger)

        return cls(logger)


__all__ = ['TradingDataManager']
