"""
Domain Model - Persisted Position
============================================================
Position model for TimescaleDB persistence (NO I/O operations)
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional, Dict


@dataclass
class PersistedPosition:
    """
    Immutable position model for TimescaleDB persistence
    
    Represents a complete arbitrage position (3-leg) for historical storage.
    This is separate from the runtime Position model in Position Manager.
    """
    
    # Position identification
    signal_id: str                    # Unique position identifier
    strategy: str                     # ARB1 or ARB2
    strike: int                       # Strike price
    
    # Entry details
    entry_timestamp: datetime
    entry_spread: float
    entry_call_price: float
    entry_put_price: float
    entry_fut_price: float
    lot_size: int
    entry_order_ids: Optional[Dict[str, str]] = None  # {call: order_id, put: order_id, fut: order_id}
    
    # Exit details (nullable until position closed)
    exit_timestamp: Optional[datetime] = None
    exit_spread: Optional[float] = None
    exit_call_price: Optional[float] = None
    exit_put_price: Optional[float] = None
    exit_fut_price: Optional[float] = None
    exit_order_ids: Optional[Dict[str, str]] = None
    
    # P&L and status
    realized_pnl: Optional[float] = None
    exit_reason: Optional[str] = None  # TARGET, STOP_LOSS, TIMEOUT, MANUAL
    status: str = "OPEN"              # OPEN, CLOSED
    
    # Metadata
    created_at: datetime = None
    updated_at: datetime = None
    
    def __post_init__(self):
        """Set default timestamps"""
        if self.created_at is None:
            object.__setattr__(self, 'created_at', datetime.now())
        if self.updated_at is None:
            object.__setattr__(self, 'updated_at', datetime.now())
    
    @property
    def is_open(self) -> bool:
        """Check if position is open"""
        return self.status == "OPEN"
    
    @property
    def is_closed(self) -> bool:
        """Check if position is closed"""
        return self.status == "CLOSED"
    
    @property
    def holding_duration_seconds(self) -> Optional[float]:
        """Calculate holding duration in seconds"""
        if self.exit_timestamp:
            return (self.exit_timestamp - self.entry_timestamp).total_seconds()
        return None
    
    @property
    def entry_total_premium(self) -> float:
        """Total entry premium (call + put + fut)"""
        return self.entry_call_price + self.entry_put_price + self.entry_fut_price
    
    @property
    def exit_total_premium(self) -> Optional[float]:
        """Total exit premium (call + put + fut)"""
        if self.exit_call_price and self.exit_put_price and self.exit_fut_price:
            return self.exit_call_price + self.exit_put_price + self.exit_fut_price
        return None
    
    def to_dict(self) -> dict:
        """Convert to dictionary for serialization"""
        return {
            'signal_id': self.signal_id,
            'strategy': self.strategy,
            'strike': self.strike,
            'entry_timestamp': self.entry_timestamp.isoformat() if isinstance(self.entry_timestamp, datetime) else self.entry_timestamp,
            'entry_spread': self.entry_spread,
            'entry_call_price': self.entry_call_price,
            'entry_put_price': self.entry_put_price,
            'entry_fut_price': self.entry_fut_price,
            'lot_size': self.lot_size,
            'entry_order_ids': self.entry_order_ids,
            'exit_timestamp': self.exit_timestamp.isoformat() if isinstance(self.exit_timestamp, datetime) else self.exit_timestamp,
            'exit_spread': self.exit_spread,
            'exit_call_price': self.exit_call_price,
            'exit_put_price': self.exit_put_price,
            'exit_fut_price': self.exit_fut_price,
            'exit_order_ids': self.exit_order_ids,
            'realized_pnl': self.realized_pnl,
            'exit_reason': self.exit_reason,
            'status': self.status,
            'created_at': self.created_at.isoformat() if isinstance(self.created_at, datetime) else self.created_at,
            'updated_at': self.updated_at.isoformat() if isinstance(self.updated_at, datetime) else self.updated_at
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> 'PersistedPosition':
        """Create from dictionary"""
        # Convert ISO strings to datetime if needed
        if isinstance(data.get('entry_timestamp'), str):
            data['entry_timestamp'] = datetime.fromisoformat(data['entry_timestamp'])
        if isinstance(data.get('exit_timestamp'), str):
            data['exit_timestamp'] = datetime.fromisoformat(data['exit_timestamp'])
        if isinstance(data.get('created_at'), str):
            data['created_at'] = datetime.fromisoformat(data['created_at'])
        if isinstance(data.get('updated_at'), str):
            data['updated_at'] = datetime.fromisoformat(data['updated_at'])
        
        return cls(**data)
