"""
Domain Model - Persisted Order
============================================================
Order model for TimescaleDB persistence (NO I/O operations)
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class PersistedOrder:
    """
    Immutable order model for TimescaleDB persistence
    
    Complete audit trail of every order placed in the system.
    """
    
    # Order identification
    order_id: str                     # Internal order ID
    broker_order_id: Optional[str]    # XTS broker order ID
    signal_id: str                    # Associated position
    
    # Order details
    symbol: str
    exchange_segment: str
    order_type: str                   # LIMIT, MARKET
    side: str                         # BUY, SELL
    quantity: int
    price: Optional[float] = None
    
    # Execution details
    status: str = "NEW"               # NEW, FILLED, REJECTED, CANCELLED
    filled_quantity: int = 0
    average_price: Optional[float] = None
    
    # Metadata
    strategy: str = "ARB1"            # ARB1, ARB2
    leg_type: Optional[str] = None    # CALL, PUT, FUTURES
    leg_index: Optional[int] = None   # 0, 1, 2
    
    # Timestamps
    created_at: datetime = None
    updated_at: datetime = None
    filled_at: Optional[datetime] = None
    
    # Execution metrics (for HFT analysis)
    submission_latency_us: Optional[int] = None   # Time to submit (microseconds)
    fill_latency_us: Optional[int] = None         # Time to fill (microseconds)
    slippage: Optional[float] = None              # Price slippage
    
    def __post_init__(self):
        """Set default timestamps"""
        if self.created_at is None:
            object.__setattr__(self, 'created_at', datetime.now())
        if self.updated_at is None:
            object.__setattr__(self, 'updated_at', datetime.now())
    
    @property
    def is_filled(self) -> bool:
        """Check if order is filled"""
        return self.status == "FILLED"
    
    @property
    def is_pending(self) -> bool:
        """Check if order is pending"""
        return self.status in ["NEW", "SUBMITTED"]
    
    @property
    def fill_percentage(self) -> float:
        """Calculate fill percentage"""
        if self.quantity > 0:
            return (self.filled_quantity / self.quantity) * 100
        return 0.0
    
    def to_dict(self) -> dict:
        """Convert to dictionary"""
        return {
            'order_id': self.order_id,
            'broker_order_id': self.broker_order_id,
            'signal_id': self.signal_id,
            'symbol': self.symbol,
            'exchange_segment': self.exchange_segment,
            'order_type': self.order_type,
            'side': self.side,
            'quantity': self.quantity,
            'price': self.price,
            'status': self.status,
            'filled_quantity': self.filled_quantity,
            'average_price': self.average_price,
            'strategy': self.strategy,
            'leg_type': self.leg_type,
            'leg_index': self.leg_index,
            'created_at': self.created_at.isoformat() if isinstance(self.created_at, datetime) else self.created_at,
            'updated_at': self.updated_at.isoformat() if isinstance(self.updated_at, datetime) else self.updated_at,
            'filled_at': self.filled_at.isoformat() if isinstance(self.filled_at, datetime) else self.filled_at,
            'submission_latency_us': self.submission_latency_us,
            'fill_latency_us': self.fill_latency_us,
            'slippage': self.slippage
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> 'PersistedOrder':
        """Create from dictionary"""
        # Convert ISO strings to datetime
        if isinstance(data.get('created_at'), str):
            data['created_at'] = datetime.fromisoformat(data['created_at'])
        if isinstance(data.get('updated_at'), str):
            data['updated_at'] = datetime.fromisoformat(data['updated_at'])
        if isinstance(data.get('filled_at'), str):
            data['filled_at'] = datetime.fromisoformat(data['filled_at'])
        
        return cls(**data)
