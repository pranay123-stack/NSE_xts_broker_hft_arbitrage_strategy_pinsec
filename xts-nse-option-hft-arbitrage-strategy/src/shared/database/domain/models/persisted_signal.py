"""
Domain Model - Persisted Signal
============================================================
Signal model for TimescaleDB persistence (NO I/O operations)
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class PersistedSignal:
    """
    Immutable signal model for TimescaleDB persistence
    
    Complete history of all strategy signals generated.
    """
    
    # Signal identification
    signal_id: str
    signal_type: str                  # ENTRY, EXIT
    strategy: str                     # ARB1, ARB2
    strike: int
    
    # Market data at signal time
    call_ltp: Optional[float] = None
    put_ltp: Optional[float] = None
    fut_ltp: Optional[float] = None
    spread: Optional[float] = None
    
    # Decision
    decision: str = "HOLD"            # ENTER, EXIT, HOLD, REJECT
    reason: Optional[str] = None      # Why this decision?
    
    # Execution status
    status: str = "PENDING"           # PENDING, FILLED, REJECTED, TIMEOUT
    oms_status: Optional[str] = None  # OMS confirmation
    
    # Timestamps
    created_at: datetime = None
    processed_at: Optional[datetime] = None
    
    def __post_init__(self):
        """Set default timestamps"""
        if self.created_at is None:
            object.__setattr__(self, 'created_at', datetime.now())
    
    @property
    def is_entry_signal(self) -> bool:
        """Check if this is an entry signal"""
        return self.signal_type == "ENTRY"
    
    @property
    def is_exit_signal(self) -> bool:
        """Check if this is an exit signal"""
        return self.signal_type == "EXIT"
    
    @property
    def is_processed(self) -> bool:
        """Check if signal has been processed"""
        return self.processed_at is not None
    
    @property
    def processing_time_ms(self) -> Optional[float]:
        """Calculate processing time in milliseconds"""
        if self.processed_at and self.created_at:
            return (self.processed_at - self.created_at).total_seconds() * 1000
        return None
    
    def to_dict(self) -> dict:
        """Convert to dictionary"""
        return {
            'signal_id': self.signal_id,
            'signal_type': self.signal_type,
            'strategy': self.strategy,
            'strike': self.strike,
            'call_ltp': self.call_ltp,
            'put_ltp': self.put_ltp,
            'fut_ltp': self.fut_ltp,
            'spread': self.spread,
            'decision': self.decision,
            'reason': self.reason,
            'status': self.status,
            'oms_status': self.oms_status,
            'created_at': self.created_at.isoformat() if isinstance(self.created_at, datetime) else self.created_at,
            'processed_at': self.processed_at.isoformat() if isinstance(self.processed_at, datetime) else self.processed_at
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> 'PersistedSignal':
        """Create from dictionary"""
        # Convert ISO strings to datetime
        if isinstance(data.get('created_at'), str):
            data['created_at'] = datetime.fromisoformat(data['created_at'])
        if isinstance(data.get('processed_at'), str):
            data['processed_at'] = datetime.fromisoformat(data['processed_at'])
        
        return cls(**data)
