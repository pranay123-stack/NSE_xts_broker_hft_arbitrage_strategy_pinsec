"""
Domain Validation - Persistence Validator
============================================================
Pure validation rules for database persistence (NO I/O operations)
"""

from typing import Tuple, Dict, Any


class PersistenceValidator:
    """
    Pure validation rules for data persistence
    
    Validates data before inserting into TimescaleDB
    """
    
    @staticmethod
    def validate_position_entry(position_data: Dict[str, Any]) -> Tuple[bool, str]:
        """
        Validate position entry data
        
        Args:
            position_data: Position data dictionary
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        # Required fields
        required_fields = ['signal_id', 'strategy', 'strike', 'entry_spread',
                          'entry_prices', 'lot_size']
        
        for field in required_fields:
            if field not in position_data:
                return False, f"Missing required field: {field}"
        
        # Validate signal_id
        if not position_data['signal_id'] or not str(position_data['signal_id']).strip():
            return False, "signal_id cannot be empty"
        
        # Validate strategy
        valid_strategies = ['ARB1', 'ARB2']
        if position_data['strategy'] not in valid_strategies:
            return False, f"Invalid strategy: {position_data['strategy']}. Must be one of {valid_strategies}"
        
        # Validate strike
        if not isinstance(position_data['strike'], (int, float)) or position_data['strike'] <= 0:
            return False, f"Invalid strike: {position_data['strike']}"
        
        # Validate lot_size
        if not isinstance(position_data['lot_size'], int) or position_data['lot_size'] <= 0:
            return False, f"Invalid lot_size: {position_data['lot_size']}"
        
        # Validate entry_prices
        entry_prices = position_data['entry_prices']
        if not isinstance(entry_prices, dict):
            return False, "entry_prices must be a dictionary"
        
        required_legs = ['call', 'put', 'fut']
        for leg in required_legs:
            if leg not in entry_prices:
                return False, f"Missing {leg} price in entry_prices"
            if not isinstance(entry_prices[leg], (int, float)):
                return False, f"Invalid {leg} price: {entry_prices[leg]}"
        
        return True, "Valid position entry data"
    
    @staticmethod
    def validate_position_exit(exit_data: Dict[str, Any]) -> Tuple[bool, str]:
        """
        Validate position exit data
        
        Args:
            exit_data: Position exit data dictionary
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        # Required fields
        required_fields = ['exit_spread', 'exit_prices', 'realized_pnl']
        
        for field in required_fields:
            if field not in exit_data:
                return False, f"Missing required field: {field}"
        
        # Validate exit_prices
        exit_prices = exit_data['exit_prices']
        if not isinstance(exit_prices, dict):
            return False, "exit_prices must be a dictionary"
        
        required_legs = ['call', 'put', 'fut']
        for leg in required_legs:
            if leg not in exit_prices:
                return False, f"Missing {leg} price in exit_prices"
            if not isinstance(exit_prices[leg], (int, float)):
                return False, f"Invalid {leg} price: {exit_prices[leg]}"
        
        # Validate realized_pnl
        if not isinstance(exit_data['realized_pnl'], (int, float)):
            return False, f"Invalid realized_pnl: {exit_data['realized_pnl']}"
        
        # Validate exit_reason if present
        if 'exit_reason' in exit_data:
            valid_reasons = ['TARGET', 'STOP_LOSS', 'TIMEOUT', 'MANUAL', 'RISK_LIMIT']
            if exit_data['exit_reason'] not in valid_reasons:
                return False, f"Invalid exit_reason: {exit_data['exit_reason']}. Must be one of {valid_reasons}"
        
        return True, "Valid position exit data"
    
    @staticmethod
    def validate_order(order_data: Dict[str, Any]) -> Tuple[bool, str]:
        """
        Validate order data
        
        Args:
            order_data: Order data dictionary
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        # Required fields
        required_fields = ['order_id', 'signal_id', 'symbol', 'side', 'quantity']
        
        for field in required_fields:
            if field not in order_data:
                return False, f"Missing required field: {field}"
        
        # Validate order_id
        if not order_data['order_id'] or not str(order_data['order_id']).strip():
            return False, "order_id cannot be empty"
        
        # Validate signal_id
        if not order_data['signal_id'] or not str(order_data['signal_id']).strip():
            return False, "signal_id cannot be empty"
        
        # Validate side
        valid_sides = ['BUY', 'SELL']
        if order_data['side'] not in valid_sides:
            return False, f"Invalid side: {order_data['side']}. Must be one of {valid_sides}"
        
        # Validate quantity
        if not isinstance(order_data['quantity'], int) or order_data['quantity'] <= 0:
            return False, f"Invalid quantity: {order_data['quantity']}"
        
        # Validate order_type if present
        if 'order_type' in order_data:
            valid_types = ['LIMIT', 'MARKET', 'STOP_LOSS', 'STOP_LIMIT']
            if order_data['order_type'] not in valid_types:
                return False, f"Invalid order_type: {order_data['order_type']}"
        
        return True, "Valid order data"
    
    @staticmethod
    def validate_signal(signal_data: Dict[str, Any]) -> Tuple[bool, str]:
        """
        Validate signal data
        
        Args:
            signal_data: Signal data dictionary
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        # Required fields
        required_fields = ['signal_id', 'signal_type', 'strategy', 'strike', 'decision']
        
        for field in required_fields:
            if field not in signal_data:
                return False, f"Missing required field: {field}"
        
        # Validate signal_id
        if not signal_data['signal_id'] or not str(signal_data['signal_id']).strip():
            return False, "signal_id cannot be empty"
        
        # Validate signal_type
        valid_types = ['ENTRY', 'EXIT']
        if signal_data['signal_type'] not in valid_types:
            return False, f"Invalid signal_type: {signal_data['signal_type']}. Must be one of {valid_types}"
        
        # Validate strategy
        valid_strategies = ['ARB1', 'ARB2']
        if signal_data['strategy'] not in valid_strategies:
            return False, f"Invalid strategy: {signal_data['strategy']}"
        
        # Validate strike
        if not isinstance(signal_data['strike'], (int, float)) or signal_data['strike'] <= 0:
            return False, f"Invalid strike: {signal_data['strike']}"
        
        # Validate decision
        valid_decisions = ['ENTER', 'EXIT', 'HOLD', 'REJECT']
        if signal_data['decision'] not in valid_decisions:
            return False, f"Invalid decision: {signal_data['decision']}. Must be one of {valid_decisions}"
        
        return True, "Valid signal data"
