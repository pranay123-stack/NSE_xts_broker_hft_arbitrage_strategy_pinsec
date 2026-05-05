"""
Domain Model - P&L Summary
============================================================
Daily P&L summary model (NO I/O operations)
"""

from dataclasses import dataclass
from datetime import date
from typing import Optional


@dataclass
class PnLSummary:
    """
    Immutable daily P&L summary model
    
    Aggregated P&L statistics for a trading day.
    """
    
    # Identification
    trade_date: date
    strategy: str                     # ARB1, ARB2
    
    # Trade counts
    total_trades: int
    winning_trades: int
    losing_trades: int
    
    # P&L metrics
    total_pnl: float
    avg_pnl: float
    max_profit: float
    max_loss: float
    pnl_stddev: Optional[float] = None
    
    # Performance metrics
    win_rate: Optional[float] = None          # Percentage
    profit_factor: Optional[float] = None     # Gross profit / Gross loss
    sharpe_ratio: Optional[float] = None
    
    # Timing metrics
    avg_holding_time_seconds: Optional[float] = None
    
    @property
    def calculated_win_rate(self) -> float:
        """Calculate win rate percentage"""
        if self.total_trades > 0:
            return (self.winning_trades / self.total_trades) * 100
        return 0.0
    
    @property
    def calculated_profit_factor(self) -> Optional[float]:
        """Calculate profit factor"""
        if self.max_loss < 0:
            gross_profit = sum([p for p in [self.max_profit] if p > 0])
            gross_loss = abs(sum([p for p in [self.max_loss] if p < 0]))
            if gross_loss > 0:
                return gross_profit / gross_loss
        return None
    
    def to_dict(self) -> dict:
        """Convert to dictionary"""
        return {
            'trade_date': self.trade_date.isoformat() if isinstance(self.trade_date, date) else self.trade_date,
            'strategy': self.strategy,
            'total_trades': self.total_trades,
            'winning_trades': self.winning_trades,
            'losing_trades': self.losing_trades,
            'total_pnl': self.total_pnl,
            'avg_pnl': self.avg_pnl,
            'max_profit': self.max_profit,
            'max_loss': self.max_loss,
            'pnl_stddev': self.pnl_stddev,
            'win_rate': self.win_rate or self.calculated_win_rate,
            'profit_factor': self.profit_factor or self.calculated_profit_factor,
            'sharpe_ratio': self.sharpe_ratio,
            'avg_holding_time_seconds': self.avg_holding_time_seconds
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> 'PnLSummary':
        """Create from dictionary"""
        # Convert ISO string to date
        if isinstance(data.get('trade_date'), str):
            data['trade_date'] = date.fromisoformat(data['trade_date'])
        
        return cls(**data)
