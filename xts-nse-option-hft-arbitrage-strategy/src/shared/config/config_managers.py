"""
================================================================================
CONFIG MANAGERS - Dedicated Config Classes for Each Module
================================================================================
This module provides type-safe, validated config manager classes for each
component of the trading system.

Usage:
    from src.shared.config.config_managers import (
        RedisConfig, XTSAPIConfig, StrategyConfig,
        OMSConfig, ExecutionConfig, PositionConfig,
        RMSConfig, MonitoringConfig, LoggingConfig
    )

    # Use in your modules
    redis_cfg = RedisConfig()
    host = redis_cfg.host
    port = redis_cfg.port

    # Or get all configs at once
    from src.shared.config.config_managers import get_all_configs
    configs = get_all_configs()
================================================================================
"""

from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from src.shared.config.config_loader import Config
from src.shared.error_management import (
    ConfigException,
    ConfigNotFoundException,
    ConfigInvalidException,
)


# ================================================================================
# BASE CONFIG MANAGER
# ================================================================================
class BaseConfigManager:
    """Base class for all config managers"""

    def __init__(self, config_section: str):
        """
        Initialize config manager.

        Args:
            config_section: The config section name (e.g., 'redis_settings')
        """
        self.config_section = config_section
        self._raw_config = None
        self._load()

    def _load(self):
        """Load config section from main config"""
        try:
            self._raw_config = getattr(Config, self.config_section)
        except AttributeError:
            raise ConfigNotFoundException(
                config_path=self.config_section,
                message=f"Config section '{self.config_section}' not found in config.yaml"
            )

    def _get(self, key_path: str, default: Any = None) -> Any:
        """
        Get nested config value using dot notation.

        Args:
            key_path: Dot-separated path (e.g., 'core.tick_processing_mode')
            default: Default value if not found

        Returns:
            Config value or default
        """
        keys = key_path.split('.')
        value = self._raw_config

        try:
            for key in keys:
                value = getattr(value, key) if hasattr(value, key) else value[key]
            return value
        except (KeyError, AttributeError, TypeError):
            return default

    def to_dict(self) -> Dict:
        """Convert config to dictionary"""
        if hasattr(self._raw_config, '__dict__'):
            return dict(self._raw_config.__dict__)
        return dict(self._raw_config)

    def reload(self):
        """Reload configuration"""
        Config.reload()
        self._load()


# ================================================================================
# REDIS SETTINGS CONFIG
# ================================================================================
class RedisConfig(BaseConfigManager):
    """Redis connection configuration"""

    def __init__(self):
        super().__init__('redis_settings')

    @property
    def host(self) -> str:
        """Redis host"""
        return self._get('HOST', 'localhost')

    @property
    def port(self) -> int:
        """Redis port"""
        return self._get('PORT', 6379)

    @property
    def db(self) -> int:
        """Redis database number"""
        return self._get('DB', 0)

    @property
    def use_streams(self) -> bool:
        """Use Redis Streams for trading signals"""
        return self._get('USE_STREAMS', True)

    @property
    def use_pubsub_for_ticks(self) -> bool:
        """Use Pub/Sub for market data"""
        return self._get('USE_PUBSUB_FOR_TICKS', True)

    def get_connection_params(self) -> Dict[str, Any]:
        """Get Redis connection parameters"""
        return {
            'host': self.host,
            'port': self.port,
            'db': self.db,
            'decode_responses': True
        }


# ================================================================================
# REDIS API CONFIG (CHANNELS & STREAMS)
# ================================================================================
class RedisAPIConfig(BaseConfigManager):
    """Redis API configuration for channels and streams"""

    def __init__(self):
        super().__init__('redis_api')

    @property
    def channels(self) -> Dict[str, str]:
        """Get all Redis channels"""
        return self._get('CHANNELS', {})

    @property
    def ticks_channel(self) -> str:
        """Ticks channel name"""
        return self._get('CHANNELS.TICKS', 'ticks_channel')

    @property
    def control_channel(self) -> str:
        """Control channel name"""
        return self._get('CHANNELS.CONTROL', 'subscription_requests')

    @property
    def signals_channel(self) -> str:
        """Signals channel name"""
        return self._get('CHANNELS.SIGNALS', 'oms:signals')

    @property
    def status_channel(self) -> str:
        """Status channel name"""
        return self._get('CHANNELS.STATUS', 'marketdata:status')

    @property
    def oms_status_channel(self) -> str:
        """OMS status channel name"""
        return self._get('CHANNELS.OMS_STATUS', 'oms:status')

    @property
    def execution_status_channel(self) -> str:
        """Execution status channel name"""
        return self._get('CHANNELS.EXECUTION_STATUS', 'execution:status')

    @property
    def streams(self) -> Dict[str, Any]:
        """Get all Redis streams config"""
        return self._get('STREAMS', {})

    @property
    def signals_stream(self) -> str:
        """Signals stream name"""
        return self._get('STREAMS.SIGNALS_STREAM', 'signals_stream')

    @property
    def orders_stream(self) -> str:
        """Orders stream name"""
        return self._get('STREAMS.ORDERS_STREAM', 'orders_stream')

    @property
    def fills_stream(self) -> str:
        """Fills stream name"""
        return self._get('STREAMS.FILLS_STREAM', 'fills_stream')

    @property
    def consumer_group(self) -> str:
        """Consumer group name"""
        return self._get('STREAMS.CONSUMER_GROUP', 'oms_consumer_group')

    @property
    def max_stream_length(self) -> int:
        """Maximum stream length"""
        return self._get('STREAMS.MAX_STREAM_LENGTH', 100000)

    @property
    def pending_claim_time(self) -> int:
        """Pending claim time in milliseconds"""
        return self._get('STREAMS.PENDING_CLAIM_TIME', 5000)


# ================================================================================
# XTS API CONFIG
# ================================================================================
class XTSAPIConfig(BaseConfigManager):
    """XTS API configuration"""

    def __init__(self):
        super().__init__('xts_api')

    # Interactive API
    @property
    def interactive_api_key(self) -> str:
        """Interactive API key"""
        return self._get('interactive.API_KEY', '')

    @property
    def interactive_api_secret(self) -> str:
        """Interactive API secret"""
        return self._get('interactive.API_SECRET', '')

    @property
    def interactive_source(self) -> str:
        """Interactive API source"""
        return self._get('interactive.SOURCE', 'WEBAPI')

    @property
    def interactive_url(self) -> str:
        """Interactive API URL"""
        return self._get('interactive.URL', 'https://imt.irage.in')

    # Market Data API
    @property
    def market_data_api_key(self) -> str:
        """Market Data API key"""
        return self._get('market_data.API_KEY', '')

    @property
    def market_data_api_secret(self) -> str:
        """Market Data API secret"""
        return self._get('market_data.API_SECRET', '')

    @property
    def market_data_source(self) -> str:
        """Market Data API source"""
        return self._get('market_data.SOURCE', 'WEBAPI')

    @property
    def market_data_url(self) -> str:
        """Market Data API URL"""
        return self._get('market_data.URL', 'https://imt.irage.in')

    @property
    def broadcast_mode(self) -> str:
        """Broadcast mode"""
        return self._get('market_data.BROADCAST_MODE', 'Full')

    @property
    def default_futures_id(self) -> int:
        """Default futures ID"""
        return self._get('market_data.DEFAULT_FUTURES_ID', 37054)

    # Connection Settings
    @property
    def session_timeout(self) -> int:
        """Session timeout in seconds"""
        return self._get('api_connection.session_timeout', 3600)

    @property
    def heartbeat_interval(self) -> int:
        """Heartbeat interval in seconds"""
        return self._get('api_connection.heartbeat_interval', 30)

    @property
    def reconnect_attempts(self) -> int:
        """Max reconnection attempts"""
        return self._get('api_connection.reconnect_attempts', 5)

    @property
    def reconnect_delay(self) -> int:
        """Reconnect delay in seconds"""
        return self._get('api_connection.reconnect_delay', 2)

    @property
    def reconnect_backoff(self) -> int:
        """Reconnect backoff multiplier"""
        return self._get('api_connection.reconnect_backoff', 2)

    @property
    def enable_auto_recovery(self) -> bool:
        """Enable auto recovery"""
        return self._get('api_connection.enable_auto_recovery', True)

    @property
    def connection_pool_size(self) -> int:
        """Connection pool size"""
        return self._get('api_connection.connection_pool_size', 5)

    def get_interactive_config(self) -> Dict[str, str]:
        """Get interactive API config as dict"""
        return {
            'API_KEY': self.interactive_api_key,
            'API_SECRET': self.interactive_api_secret,
            'SOURCE': self.interactive_source,
            'URL': self.interactive_url
        }

    def get_market_data_config(self) -> Dict[str, Any]:
        """Get market data API config as dict"""
        return {
            'API_KEY': self.market_data_api_key,
            'API_SECRET': self.market_data_api_secret,
            'SOURCE': self.market_data_source,
            'URL': self.market_data_url,
            'BROADCAST_MODE': self.broadcast_mode,
            'DEFAULT_FUTURES_ID': self.default_futures_id
        }


# ================================================================================
# STRATEGY CONFIG
# ================================================================================
class StrategyConfig(BaseConfigManager):
    """Strategy configuration"""

    def __init__(self):
        super().__init__('strategy')

    @property
    def name(self) -> str:
        """Strategy name"""
        return self._get('name', 'Arbitrage')

    @property
    def type(self) -> str:
        """Strategy type"""
        return self._get('type', 'put_call_parity')

    # Entry thresholds
    @property
    def min_spread_threshold(self) -> float:
        """Minimum spread threshold"""
        return self._get('entry.min_spread_threshold', 0.5)

    @property
    def max_spread_threshold(self) -> float:
        """Maximum spread threshold"""
        return self._get('entry.max_spread_threshold', 50.0)

    @property
    def min_expected_pnl_per_lot(self) -> float:
        """Minimum expected P&L per lot"""
        return self._get('entry.min_expected_pnl_per_lot', 10.0)

    # Exit thresholds
    @property
    def profit_target(self) -> float:
        """Profit target"""
        return self._get('exit.profit_target', 50.0)

    @property
    def stop_loss(self) -> float:
        """Stop loss"""
        return self._get('exit.stop_loss', -200.0)

    @property
    def max_holding_time(self) -> int:
        """Maximum holding time in seconds"""
        return self._get('exit.max_holding_time', 300)

    @property
    def convergence_threshold(self) -> float:
        """Convergence threshold"""
        return self._get('exit.convergence_threshold', 0.1)

    # Behavior
    @property
    def strategy_check_interval(self) -> float:
        """Strategy check interval in seconds"""
        return self._get('behavior.strategy_check_interval', 0.1)

    @property
    def strategy_start_time(self) -> str:
        """Strategy start time (when to start looking for entries)"""
        return self._get('behavior.strategy_start_time', '09:15:00')

    @property
    def no_new_entry_time(self) -> str:
        """No new entry time (stop new positions before market close)"""
        return self._get('behavior.no_new_entry_time', '15:25')

    @property
    def market_end_time(self) -> str:
        """Market end time (exit all positions and shutdown)"""
        return self._get('behavior.market_end_time', '15:30')

    # Costs
    @property
    def estimated_transaction_cost(self) -> float:
        """Estimated transaction cost"""
        return self._get('costs.estimated_transaction_cost', 50.0)

    @property
    def brokerage_per_lot(self) -> float:
        """Brokerage per lot"""
        return self._get('costs.brokerage_per_lot', 20.0)

    @property
    def slippage_factor(self) -> float:
        """Slippage factor"""
        return self._get('costs.slippage_factor', 0.5)


# ================================================================================
# OMS CONFIG
# ================================================================================
class OMSConfig(BaseConfigManager):
    """OMS (Order Management System) configuration"""

    def __init__(self):
        super().__init__('oms_settings')

    # Core settings
    @property
    def tick_processing_mode(self) -> str:
        """Tick processing mode"""
        return self._get('core.tick_processing_mode', 'realtime')

    @property
    def order_routing_mode(self) -> str:
        """Order routing mode"""
        return self._get('core.order_routing_mode', 'direct')

    @property
    def enable_order_book(self) -> bool:
        """Enable order book"""
        return self._get('core.enable_order_book', True)

    @property
    def enable_position_tracking(self) -> bool:
        """Enable position tracking"""
        return self._get('core.enable_position_tracking', True)

    @property
    def enable_audit_trail(self) -> bool:
        """Enable audit trail"""
        return self._get('core.enable_audit_trail', True)

    # Order management
    @property
    def order_type(self) -> str:
        """Default order type"""
        return self._get('order_management.order_type', 'LIMIT')

    @property
    def product_type(self) -> str:
        """Product type"""
        return self._get('order_management.product_type', 'NRML')

    @property
    def validity(self) -> str:
        """Order validity"""
        return self._get('order_management.validity', 'DAY')

    @property
    def price_offset(self) -> float:
        """Price offset for limit orders"""
        return self._get('order_management.price_offset', 0.5)

    @property
    def enable_order_modification(self) -> bool:
        """Enable order modification"""
        return self._get('order_management.enable_order_modification', True)

    @property
    def enable_order_cancellation(self) -> bool:
        """Enable order cancellation"""
        return self._get('order_management.enable_order_cancellation', True)

    @property
    def max_simultaneous_orders(self) -> int:
        """Maximum simultaneous orders"""
        return self._get('order_management.max_simultaneous_orders', 100)

    @property
    def order_queue_size(self) -> int:
        """Order queue size"""
        return self._get('order_management.order_queue_size', 1000)

    # Retry logic
    @property
    def max_retries(self) -> int:
        """Maximum retry attempts"""
        return self._get('retry.max_retries', 3)

    @property
    def retry_delay(self) -> float:
        """Retry delay in seconds"""
        return self._get('retry.retry_delay', 0.5)

    @property
    def backoff_multiplier(self) -> float:
        """Backoff multiplier"""
        return self._get('retry.backoff_multiplier', 1.5)

    @property
    def retry_on_network_error(self) -> bool:
        """Retry on network error"""
        return self._get('retry.retry_on_network_error', True)

    @property
    def retry_on_timeout(self) -> bool:
        """Retry on timeout"""
        return self._get('retry.retry_on_timeout', True)

    @property
    def retry_on_rejection(self) -> bool:
        """Retry on rejection"""
        return self._get('retry.retry_on_rejection', False)

    # Latency monitoring
    @property
    def enable_latency_monitoring(self) -> bool:
        """Enable latency monitoring"""
        return self._get('latency.enable_monitoring', True)

    @property
    def warn_threshold_ms(self) -> int:
        """Warning threshold in milliseconds"""
        return self._get('latency.warn_threshold_ms', 50)

    @property
    def error_threshold_ms(self) -> int:
        """Error threshold in milliseconds"""
        return self._get('latency.error_threshold_ms', 200)

    # Paper trading
    @property
    def simulated_fill_delay_ms(self) -> int:
        """Simulated fill delay in milliseconds"""
        return self._get('paper_trading.simulated_fill_delay_ms', 10)

    @property
    def fill_probability(self) -> float:
        """Fill probability"""
        return self._get('paper_trading.fill_probability', 0.95)

    @property
    def simulate_partial_fills(self) -> bool:
        """Simulate partial fills"""
        return self._get('paper_trading.simulate_partial_fills', True)

    @property
    def simulate_rejections(self) -> bool:
        """Simulate rejections"""
        return self._get('paper_trading.simulate_rejections', True)

    @property
    def rejection_rate(self) -> float:
        """Rejection rate"""
        return self._get('paper_trading.rejection_rate', 0.02)

    @property
    def simulate_slippage(self) -> bool:
        """Simulate slippage"""
        return self._get('paper_trading.simulate_slippage', True)

    @property
    def avg_slippage_points(self) -> float:
        """Average slippage points"""
        return self._get('paper_trading.avg_slippage_points', 0.25)

    # State persistence
    @property
    def enable_persistence(self) -> bool:
        """Enable state persistence"""
        return self._get('state.enable_persistence', True)

    @property
    def persistence_backend(self) -> str:
        """Persistence backend"""
        return self._get('state.persistence_backend', 'dual')

    @property
    def save_interval(self) -> int:
        """Save interval in seconds"""
        return self._get('state.save_interval', 10)

    # TimescaleDB config
    @property
    def timescaledb_enabled(self) -> bool:
        """TimescaleDB enabled"""
        return self._get('state.timescaledb.enabled', True)

    @property
    def timescaledb_host(self) -> str:
        """TimescaleDB host"""
        return self._get('state.timescaledb.host', 'localhost')

    @property
    def timescaledb_port(self) -> int:
        """TimescaleDB port"""
        return self._get('state.timescaledb.port', 5432)

    @property
    def timescaledb_database(self) -> str:
        """TimescaleDB database"""
        return self._get('state.timescaledb.database', 'trading_state')

    @property
    def timescaledb_user(self) -> str:
        """TimescaleDB user"""
        return self._get('state.timescaledb.user', 'trading_user')

    @property
    def timescaledb_password(self) -> str:
        """TimescaleDB password"""
        return self._get('state.timescaledb.password', 'TradingSecure2024!')


# ================================================================================
# EXECUTION CONFIG
# ================================================================================
class ExecutionConfig(BaseConfigManager):
    """Execution engine configuration"""

    def __init__(self):
        super().__init__('execution_settings')

    # Core execution
    @property
    def execution_mode(self) -> str:
        """Execution mode"""
        return self._get('core.execution_mode', 'atomic')

    @property
    def decision_engine(self) -> str:
        """Decision engine"""
        return self._get('core.decision_engine', 'rule_based')

    @property
    def enable_multi_leg_execution(self) -> bool:
        """Enable multi-leg execution"""
        return self._get('core.enable_multi_leg_execution', True)

    @property
    def ensure_atomicity(self) -> bool:
        """Ensure atomicity"""
        return self._get('core.ensure_atomicity', True)

    @property
    def max_execution_time_ms(self) -> int:
        """Maximum execution time in milliseconds"""
        return self._get('core.max_execution_time_ms', 500)

    # Decision engine
    @property
    def tick_processing_latency_ms(self) -> int:
        """Tick processing latency target in milliseconds"""
        return self._get('decision.tick_processing_latency_ms', 1)

    @property
    def decision_latency_ms(self) -> int:
        """Decision latency target in milliseconds"""
        return self._get('decision.decision_latency_ms', 5)

    @property
    def enable_pre_trade_checks(self) -> bool:
        """Enable pre-trade checks"""
        return self._get('decision.enable_pre_trade_checks', True)

    @property
    def enable_price_validation(self) -> bool:
        """Enable price validation"""
        return self._get('decision.enable_price_validation', True)

    @property
    def enable_liquidity_checks(self) -> bool:
        """Enable liquidity checks"""
        return self._get('decision.enable_liquidity_checks', True)

    @property
    def min_liquidity_threshold(self) -> int:
        """Minimum liquidity threshold"""
        return self._get('decision.min_liquidity_threshold', 100)

    # Execution strategies
    def get_strategy_config(self, strategy: str) -> Dict[str, Any]:
        """Get execution strategy configuration"""
        return self._get(f'strategies.{strategy}', {})

    @property
    def ultra_aggressive_enabled(self) -> bool:
        """Ultra aggressive strategy enabled"""
        return self._get('strategies.ultra_aggressive.enabled', True)

    @property
    def aggressive_enabled(self) -> bool:
        """Aggressive strategy enabled"""
        return self._get('strategies.aggressive.enabled', True)

    @property
    def neutral_enabled(self) -> bool:
        """Neutral strategy enabled"""
        return self._get('strategies.neutral.enabled', True)

    @property
    def passive_enabled(self) -> bool:
        """Passive strategy enabled"""
        return self._get('strategies.passive.enabled', True)

    # Slippage management
    @property
    def enable_slippage_monitoring(self) -> bool:
        """Enable slippage monitoring"""
        return self._get('slippage.enable_monitoring', True)

    @property
    def max_allowed_slippage_points(self) -> float:
        """Maximum allowed slippage in points"""
        return self._get('slippage.max_allowed_slippage_points', 2.0)

    @property
    def track_slippage_stats(self) -> bool:
        """Track slippage statistics"""
        return self._get('slippage.track_slippage_stats', True)

    @property
    def abort_on_high_slippage(self) -> bool:
        """Abort on high slippage"""
        return self._get('slippage.abort_on_high_slippage', True)

    # Timing
    @property
    def enable_tick_synchronization(self) -> bool:
        """Enable tick synchronization"""
        return self._get('timing.enable_tick_synchronization', True)

    @property
    def max_tick_age_ms(self) -> int:
        """Maximum tick age in milliseconds"""
        return self._get('timing.max_tick_age_ms', 100)

    # Parallel Execution (for large orders)
    @property
    def parallel_execution_enabled(self) -> bool:
        """Execute all legs in parallel"""
        return self._get('parallel_execution.enabled', True)

    @property
    def parallel_execution_timeout_seconds(self) -> float:
        """Max time to wait for all parallel legs"""
        return self._get('parallel_execution.timeout_seconds', 5.0)

    @property
    def parallel_use_with_iceberg(self) -> bool:
        """Use iceberg orders with parallel execution"""
        return self._get('parallel_execution.use_with_iceberg', True)

    # Iceberg Orders (hidden liquidity)
    @property
    def iceberg_orders_enabled(self) -> bool:
        """Enable iceberg orders for large orders"""
        return self._get('iceberg_orders.enabled', True)

    @property
    def iceberg_threshold_lots(self) -> int:
        """Use iceberg for orders > N lots"""
        return self._get('iceberg_orders.threshold_lots', 50)

    @property
    def iceberg_slice_size_lots(self) -> int:
        """Show N lots at a time (hide rest)"""
        return self._get('iceberg_orders.slice_size_lots', 25)

    @property
    def iceberg_slice_delay_ms(self) -> int:
        """Delay between iceberg slices in milliseconds"""
        return self._get('iceberg_orders.slice_delay_ms', 100)

    @property
    def iceberg_max_slices(self) -> int:
        """Maximum number of slices per order"""
        return self._get('iceberg_orders.max_slices', 50)

    # TWAP (Time-Weighted Average Price)
    @property
    def twap_enabled(self) -> bool:
        """Enable TWAP execution"""
        return self._get('twap.enabled', True)

    @property
    def twap_min_duration_seconds(self) -> int:
        """Minimum TWAP execution window"""
        return self._get('twap.min_duration_seconds', 30)

    @property
    def twap_max_duration_seconds(self) -> int:
        """Maximum TWAP execution window"""
        return self._get('twap.max_duration_seconds', 300)

    @property
    def twap_min_slice_qty(self) -> int:
        """Minimum quantity per TWAP slice"""
        return self._get('twap.min_slice_qty', 10)

    @property
    def twap_adaptive_timing(self) -> bool:
        """Adjust TWAP timing based on market conditions"""
        return self._get('twap.adaptive_timing', True)

    # VWAP (Volume-Weighted Average Price)
    @property
    def vwap_enabled(self) -> bool:
        """Enable VWAP execution"""
        return self._get('vwap.enabled', False)

    @property
    def vwap_min_slice_qty(self) -> int:
        """Minimum quantity per VWAP slice"""
        return self._get('vwap.min_slice_qty', 10)

    @property
    def vwap_volume_lookback_minutes(self) -> int:
        """Volume data lookback period"""
        return self._get('vwap.volume_lookback_minutes', 15)

    @property
    def vwap_participation_rate(self) -> float:
        """Max percentage of market volume per slice"""
        return self._get('vwap.participation_rate', 0.1)

    # Execution Monitoring
    @property
    def execution_monitor_slippage(self) -> bool:
        """Monitor execution slippage"""
        return self._get('execution_monitoring.monitor_slippage', True)

    @property
    def execution_max_acceptable_slippage_points(self) -> float:
        """Alert if slippage exceeds this threshold"""
        return self._get('execution_monitoring.max_acceptable_slippage_points', 0.5)

    @property
    def execution_alert_on_high_slippage(self) -> bool:
        """Alert on high slippage"""
        return self._get('execution_monitoring.alert_on_high_slippage', True)

    @property
    def execution_log_metrics(self) -> bool:
        """Log execution metrics"""
        return self._get('execution_monitoring.log_execution_metrics', True)

    @property
    def execution_track_execution_time(self) -> bool:
        """Track execution time"""
        return self._get('execution_monitoring.track_execution_time', True)

    @property
    def execution_track_fill_rate(self) -> bool:
        """Track fill rate"""
        return self._get('execution_monitoring.track_fill_rate', True)

    @property
    def execution_track_information_leakage(self) -> bool:
        """Track information leakage"""
        return self._get('execution_monitoring.track_information_leakage', True)

    @property
    def execution_log_interval_seconds(self) -> int:
        """Log interval for execution metrics"""
        return self._get('execution_monitoring.log_interval_seconds', 60)


# ================================================================================
# POSITION CONFIG
# ================================================================================
class PositionConfig(BaseConfigManager):
    """Position management configuration"""

    def __init__(self):
        super().__init__('position_settings')

    # Position limits
    @property
    def max_positions(self) -> int:
        """Maximum concurrent positions"""
        return self._get('limits.max_positions', 20)

    @property
    def max_position_size(self) -> int:
        """Maximum position size in contracts"""
        return self._get('limits.max_position_size', 500)

    @property
    def max_position_value(self) -> float:
        """Maximum position value"""
        return self._get('limits.max_position_value', 1000000.0)

    @property
    def max_contracts_per_instrument(self) -> int:
        """Maximum contracts per instrument"""
        return self._get('limits.max_contracts_per_instrument', 200)

    @property
    def max_concentration_pct(self) -> float:
        """Maximum concentration percentage"""
        return self._get('limits.max_concentration_pct', 20.0)

    @property
    def max_symbol_exposure(self) -> float:
        """Maximum symbol exposure"""
        return self._get('limits.max_symbol_exposure', 1000000)

    @property
    def max_position_drawdown_pct(self) -> float:
        """Maximum position drawdown percentage"""
        return self._get('limits.max_position_drawdown_pct', 10.0)

    @property
    def max_open_orders(self) -> int:
        """Maximum open orders"""
        return self._get('limits.max_open_orders', 50)

    # Position tracking
    @property
    def enable_position_tracking(self) -> bool:
        """Enable position tracking"""
        return self._get('tracking.enable_position_tracking', True)

    @property
    def enable_real_time_pnl(self) -> bool:
        """Enable real-time P&L calculation"""
        return self._get('tracking.enable_real_time_pnl', True)

    @property
    def pnl_calculation_interval(self) -> int:
        """P&L calculation interval in seconds"""
        return self._get('tracking.pnl_calculation_interval', 1)

    @property
    def enable_position_alerts(self) -> bool:
        """Enable position alerts"""
        return self._get('tracking.enable_position_alerts', True)

    @property
    def alert_on_drawdown_pct(self) -> float:
        """Alert on drawdown percentage"""
        return self._get('tracking.alert_on_drawdown_pct', 5.0)


# ================================================================================
# RMS CONFIG (Risk Management System)
# ================================================================================
class RMSConfig(BaseConfigManager):
    """Risk Management System configuration"""

    def __init__(self):
        super().__init__('rms_settings')

    @property
    def enable_monitoring(self) -> bool:
        """Enable risk monitoring"""
        return self._get('enable_monitoring', True)

    @property
    def monitoring_interval_sec(self) -> int:
        """Monitoring interval in seconds"""
        return self._get('monitoring_interval_sec', 5)

    # Pre-trade checks
    @property
    def pre_trade_checks_enabled(self) -> bool:
        """Pre-trade checks enabled"""
        return self._get('pre_trade_checks.enabled', True)

    @property
    def check_position_limits(self) -> bool:
        """Check position limits"""
        return self._get('pre_trade_checks.check_position_limits', True)

    @property
    def check_order_limits(self) -> bool:
        """Check order limits"""
        return self._get('pre_trade_checks.check_order_limits', True)

    @property
    def check_portfolio_limits(self) -> bool:
        """Check portfolio limits"""
        return self._get('pre_trade_checks.check_portfolio_limits', True)

    @property
    def check_pnl_limits(self) -> bool:
        """Check P&L limits"""
        return self._get('pre_trade_checks.check_pnl_limits', True)

    @property
    def check_timeout_ms(self) -> int:
        """Check timeout in milliseconds"""
        return self._get('pre_trade_checks.check_timeout_ms', 5)

    # Portfolio limits
    @property
    def total_capital(self) -> float:
        """Total capital"""
        return self._get('portfolio_limits.total_capital', 1000000)

    @property
    def max_capital_allocation(self) -> float:
        """Maximum capital allocation"""
        return self._get('portfolio_limits.max_capital_allocation', 800000)

    @property
    def max_leverage(self) -> float:
        """Maximum leverage"""
        return self._get('portfolio_limits.max_leverage', 3.0)

    @property
    def max_gross_exposure(self) -> float:
        """Maximum gross exposure"""
        return self._get('portfolio_limits.max_gross_exposure', 3000000)

    @property
    def max_net_exposure_pct(self) -> float:
        """Maximum net exposure percentage"""
        return self._get('portfolio_limits.max_net_exposure_pct', 50.0)

    # Order limits
    @property
    def max_order_value(self) -> float:
        """Maximum order value"""
        return self._get('order_limits.max_order_value', 1000000)

    @property
    def max_order_quantity(self) -> int:
        """Maximum order quantity"""
        return self._get('order_limits.max_order_quantity', 1000)

    @property
    def max_orders_per_second(self) -> int:
        """Maximum orders per second"""
        return self._get('order_limits.max_orders_per_second', 10)

    @property
    def max_orders_per_minute(self) -> int:
        """Maximum orders per minute"""
        return self._get('order_limits.max_orders_per_minute', 100)

    @property
    def max_orders_per_hour(self) -> int:
        """Maximum orders per hour"""
        return self._get('order_limits.max_orders_per_hour', 1000)

    @property
    def max_orders_per_day(self) -> int:
        """Maximum orders per day"""
        return self._get('order_limits.max_orders_per_day', 5000)

    @property
    def max_price_deviation_pct(self) -> float:
        """Maximum price deviation percentage"""
        return self._get('order_limits.max_price_deviation_pct', 5.0)

    # P&L limits
    @property
    def max_daily_loss(self) -> float:
        """Maximum daily loss"""
        return self._get('pnl_limits.max_daily_loss', 50000)

    @property
    def max_daily_loss_pct(self) -> float:
        """Maximum daily loss percentage"""
        return self._get('pnl_limits.max_daily_loss_pct', 5.0)

    @property
    def max_weekly_loss(self) -> float:
        """Maximum weekly loss"""
        return self._get('pnl_limits.max_weekly_loss', 150000)

    @property
    def max_monthly_loss(self) -> float:
        """Maximum monthly loss"""
        return self._get('pnl_limits.max_monthly_loss', 500000)

    @property
    def max_loss_per_trade(self) -> float:
        """Maximum loss per trade"""
        return self._get('pnl_limits.max_loss_per_trade', -2000.0)

    @property
    def max_consecutive_losses(self) -> int:
        """Maximum consecutive losses"""
        return self._get('pnl_limits.max_consecutive_losses', 5)

    @property
    def max_drawdown_pct(self) -> float:
        """Maximum drawdown percentage"""
        return self._get('pnl_limits.max_drawdown_pct', 15.0)

    @property
    def circuit_breaker_loss(self) -> float:
        """Circuit breaker loss threshold"""
        return self._get('pnl_limits.circuit_breaker_loss', 50000)

    # Circuit breaker
    @property
    def circuit_breaker_enabled(self) -> bool:
        """Circuit breaker enabled"""
        return self._get('circuit_breaker.enabled', True)

    @property
    def cb_max_orders_per_second(self) -> int:
        """Circuit breaker: max orders per second"""
        return self._get('circuit_breaker.max_orders_per_second', 100)

    @property
    def cb_max_orders_per_minute(self) -> int:
        """Circuit breaker: max orders per minute"""
        return self._get('circuit_breaker.max_orders_per_minute', 1000)

    @property
    def cb_max_daily_orders(self) -> int:
        """Circuit breaker: max daily orders"""
        return self._get('circuit_breaker.max_daily_orders', 10000)

    @property
    def cb_trigger_on_daily_loss(self) -> float:
        """Circuit breaker: trigger on daily loss"""
        return self._get('circuit_breaker.trigger_on_daily_loss', 50000)

    @property
    def cb_trigger_on_drawdown_pct(self) -> float:
        """Circuit breaker: trigger on drawdown percentage"""
        return self._get('circuit_breaker.trigger_on_drawdown_pct', 15.0)

    @property
    def cb_cooldown_seconds(self) -> int:
        """Circuit breaker: cooldown in seconds"""
        return self._get('circuit_breaker.cooldown_seconds', 300)

    # Kill Switch
    @property
    def kill_switch_enabled(self) -> bool:
        """Kill switch enabled"""
        return self._get('kill_switch.ENABLED', True)

    @property
    def ks_auto_cancel_orders(self) -> bool:
        """Kill switch: auto cancel orders"""
        return self._get('kill_switch.actions.auto_cancel_orders', True)

    @property
    def ks_auto_close_positions(self) -> bool:
        """Kill switch: auto close positions"""
        return self._get('kill_switch.actions.auto_close_positions', False)

    @property
    def ks_stop_new_orders(self) -> bool:
        """Kill switch: stop new orders"""
        return self._get('kill_switch.actions.stop_new_orders', True)

    @property
    def ks_send_alert(self) -> bool:
        """Kill switch: send alert"""
        return self._get('kill_switch.actions.send_alert', True)

    @property
    def ks_require_manual_reset(self) -> bool:
        """Kill switch: require manual reset"""
        return self._get('kill_switch.actions.require_manual_reset', True)

    @property
    def ks_critical_loss_threshold(self) -> float:
        """Kill switch: critical loss threshold"""
        return self._get('kill_switch.triggers.critical_loss_threshold', 100000)

    @property
    def ks_max_daily_loss_reached(self) -> bool:
        """Kill switch: trigger on max daily loss"""
        return self._get('kill_switch.triggers.max_daily_loss_reached', True)

    @property
    def ks_api_connection_lost(self) -> bool:
        """Kill switch: trigger on API connection lost"""
        return self._get('kill_switch.triggers.api_connection_lost', True)

    @property
    def ks_redis_connection_lost(self) -> bool:
        """Kill switch: trigger on Redis connection lost"""
        return self._get('kill_switch.triggers.redis_connection_lost', True)

    @property
    def ks_high_latency_detected(self) -> bool:
        """Kill switch: trigger on high latency"""
        return self._get('kill_switch.triggers.high_latency_detected', True)

    @property
    def ks_latency_threshold_ms(self) -> int:
        """Kill switch: latency threshold in milliseconds"""
        return self._get('kill_switch.triggers.latency_threshold_ms', 1000)

    def get_kill_switch_config(self) -> Dict[str, Any]:
        """Get complete kill switch configuration"""
        return {
            'enabled': self.kill_switch_enabled,
            'actions': {
                'auto_cancel_orders': self.ks_auto_cancel_orders,
                'auto_close_positions': self.ks_auto_close_positions,
                'stop_new_orders': self.ks_stop_new_orders,
                'send_alert': self.ks_send_alert,
                'require_manual_reset': self.ks_require_manual_reset
            },
            'triggers': {
                'critical_loss_threshold': self.ks_critical_loss_threshold,
                'max_daily_loss_reached': self.ks_max_daily_loss_reached,
                'api_connection_lost': self.ks_api_connection_lost,
                'redis_connection_lost': self.ks_redis_connection_lost,
                'high_latency_detected': self.ks_high_latency_detected,
                'latency_threshold_ms': self.ks_latency_threshold_ms
            }
        }


# ================================================================================
# MONITORING CONFIG
# ================================================================================
class MonitoringConfig(BaseConfigManager):
    """Monitoring configuration"""

    def __init__(self):
        super().__init__('monitoring_settings')

    # Metrics
    @property
    def metrics_enabled(self) -> bool:
        """Metrics collection enabled"""
        return self._get('metrics.enabled', True)

    @property
    def collection_interval(self) -> int:
        """Collection interval in seconds"""
        return self._get('metrics.collection_interval', 1)

    @property
    def retention_period(self) -> int:
        """Retention period in seconds"""
        return self._get('metrics.retention_period', 86400)

    # Health monitoring
    @property
    def health_enabled(self) -> bool:
        """Health monitoring enabled"""
        return self._get('health.enabled', True)

    @property
    def health_check_interval(self) -> int:
        """Health check interval in seconds"""
        return self._get('health.check_interval', 5)

    @property
    def health_components(self) -> List[str]:
        """Health monitoring components"""
        return self._get('health.components', [])

    # Dashboard
    @property
    def dashboard_enabled(self) -> bool:
        """Dashboard enabled"""
        return self._get('dashboard.enable', True)

    @property
    def dashboard_update_interval(self) -> int:
        """Dashboard update interval in seconds"""
        return self._get('dashboard.update_interval', 1)

    @property
    def dashboard_metrics(self) -> List[str]:
        """Dashboard metrics"""
        return self._get('dashboard.metrics', [])

    # Alerts
    @property
    def alerts_enabled(self) -> bool:
        """Alerts enabled"""
        return self._get('alerts.enabled', True)

    @property
    def alert_channels(self) -> List[str]:
        """Alert channels"""
        return self._get('alerts.alert_channels', ['console', 'log'])

    @property
    def alert_levels(self) -> List[str]:
        """Alert levels"""
        return self._get('alerts.alert_levels', ['WARNING', 'ERROR', 'CRITICAL'])


# ================================================================================
# LOGGING CONFIG
# ================================================================================
class LoggingConfig(BaseConfigManager):
    """Logging configuration"""

    def __init__(self):
        super().__init__('logging_settings')

    @property
    def enabled(self) -> bool:
        """Logging enabled"""
        return self._get('enabled', True)

    @property
    def file(self) -> str:
        """Log file path"""
        return self._get('file', 'logs/app.log')

    @property
    def level(self) -> str:
        """Log level"""
        return self._get('level', 'INFO')

    @property
    def console(self) -> bool:
        """Console logging enabled"""
        return self._get('console', True)

    # Rotation
    @property
    def rotation_enabled(self) -> bool:
        """Log rotation enabled"""
        return self._get('rotation.enabled', True)

    @property
    def max_size_mb(self) -> int:
        """Maximum log file size in MB"""
        return self._get('rotation.max_size_mb', 100)

    @property
    def max_files(self) -> int:
        """Maximum number of log files"""
        return self._get('rotation.max_files', 10)

    @property
    def compress(self) -> bool:
        """Compress old logs"""
        return self._get('rotation.compress', True)

    # Component-specific logging
    @property
    def component_levels(self) -> Dict[str, str]:
        """Component-specific log levels"""
        return self._get('components', {})

    def get_component_level(self, component: str) -> str:
        """Get log level for specific component"""
        return self._get(f'components.{component}', self.level)


# ================================================================================
# NSE MARKET TIMING CONFIG
# ================================================================================
class NSEMarketTimingConfig(BaseConfigManager):
    """NSE Market Timing configuration"""

    def __init__(self):
        super().__init__('NSE_Market_Timing')

    # Pre-open Session
    @property
    def pre_open_enabled(self) -> bool:
        """Whether pre-open session is enabled"""
        return self._get('pre_open.enabled', False)

    @property
    def pre_open_order_entry_start(self) -> str:
        """Pre-open order entry start time"""
        return self._get('pre_open.order_entry_start', '09:00:00')

    @property
    def pre_open_order_entry_end(self) -> str:
        """Pre-open order entry end time"""
        return self._get('pre_open.order_entry_end', '09:08:00')

    # Regular Trading Session
    @property
    def market_open(self) -> str:
        """Market open time"""
        return self._get('regular_session.market_open', '09:15:00')

    @property
    def market_close(self) -> str:
        """Market close time"""
        return self._get('regular_session.market_close', '15:30:00')

    # Closing Session
    @property
    def closing_session_enabled(self) -> bool:
        """Whether closing session is enabled"""
        return self._get('closing_session.enabled', False)

    @property
    def closing_session_start(self) -> str:
        """Closing session start time"""
        return self._get('closing_session.session_start', '15:40:00')

    @property
    def closing_session_end(self) -> str:
        """Closing session end time"""
        return self._get('closing_session.session_end', '16:00:00')

    # Block Deals
    @property
    def block_deals_enabled(self) -> bool:
        """Whether block deals are enabled"""
        return self._get('block_deals.enabled', False)

    # Strategy Timing
    @property
    def strategy_start_time(self) -> str:
        """When to start trading strategy"""
        return self._get('strategy_timing.start_time', '09:15:00')

    @property
    def no_new_entry_time(self) -> str:
        """Stop accepting new entries (5 min before close)"""
        return self._get('strategy_timing.no_new_entry_time', '15:25')

    @property
    def force_exit_time(self) -> str:
        """Force exit all positions"""
        return self._get('strategy_timing.force_exit_time', '15:30')

    @property
    def check_interval(self) -> float:
        """Strategy check interval in seconds"""
        return self._get('strategy_timing.check_interval', 0.1)


# ================================================================================
# NSE MARKET HOLIDAYS CONFIG
# ================================================================================
class NSEMarketHolidaysConfig(BaseConfigManager):
    """NSE Market Holidays configuration"""

    def __init__(self):
        super().__init__('NSE_Market_Holidays')

    @property
    def enabled(self) -> bool:
        """Whether holiday checking is enabled"""
        return self._get('enabled', True)

    @property
    def auto_check(self) -> bool:
        """Auto-check if today is a holiday before trading"""
        return self._get('auto_check', True)

    @property
    def holidays_2025(self) -> List[str]:
        """List of NSE holidays in 2025 (YYYY-MM-DD format)"""
        return self._get('holidays_2025', [])

    @property
    def muhurat_trading_enabled(self) -> bool:
        """Whether Muhurat trading is enabled"""
        return self._get('muhurat_trading.enabled', False)

    @property
    def muhurat_date(self) -> str:
        """Muhurat trading date"""
        return self._get('muhurat_trading.date', '2025-11-01')

    @property
    def muhurat_start_time(self) -> str:
        """Muhurat trading start time"""
        return self._get('muhurat_trading.start_time', '18:00:00')

    @property
    def muhurat_end_time(self) -> str:
        """Muhurat trading end time"""
        return self._get('muhurat_trading.end_time', '19:15:00')

    def is_holiday(self, date_str: str) -> bool:
        """
        Check if given date is a holiday.

        Args:
            date_str: Date in YYYY-MM-DD format

        Returns:
            True if holiday, False otherwise
        """
        if not self.enabled:
            return False
        return date_str in self.holidays_2025

    def is_today_holiday(self) -> bool:
        """Check if today is a holiday"""
        from datetime import datetime
        today = datetime.now().strftime("%Y-%m-%d")
        return self.is_holiday(today)


# ================================================================================
# NSE LIMITS CONFIG
# ================================================================================
class NSELimitsConfig(BaseConfigManager):
    """NSE Position and Order Limits configuration"""

    def __init__(self):
        super().__init__('NSE_Limits')

    # Position Limits - NIFTY Options
    @property
    def nifty_options_max_oi_per_contract(self) -> int:
        """Max open interest per NIFTY option contract"""
        return self._get('position_limits.nifty_options.max_open_interest_per_contract', 6750000000)

    @property
    def nifty_options_max_position_per_client(self) -> int:
        """Max position per client for NIFTY options (quantity)"""
        return self._get('position_limits.nifty_options.max_position_per_client', 500000)

    # Position Limits - NIFTY Futures
    @property
    def nifty_futures_max_oi_per_contract(self) -> int:
        """Max open interest per NIFTY futures contract"""
        return self._get('position_limits.nifty_futures.max_open_interest_per_contract', 6750000000)

    @property
    def nifty_futures_max_position_per_client(self) -> int:
        """Max position per client for NIFTY futures (quantity)"""
        return self._get('position_limits.nifty_futures.max_position_per_client', 500000)

    # Combined Limits
    @property
    def max_notional_value(self) -> float:
        """Max notional value per client"""
        return self._get('position_limits.combined_limits.max_notional_value', 50000000.0)

    @property
    def max_contracts(self) -> int:
        """Max contracts across F&O"""
        return self._get('position_limits.combined_limits.max_contracts', 1000)

    # Order Limits
    @property
    def max_order_value(self) -> float:
        """Max order value per order"""
        return self._get('order_limits.max_order_value', 10000000.0)

    @property
    def max_order_quantity(self) -> int:
        """Max quantity per order"""
        return self._get('order_limits.max_order_quantity', 50000)

    @property
    def max_orders_per_second(self) -> int:
        """Max orders per second (rate limit)"""
        return self._get('order_limits.max_orders_per_second', 10)

    @property
    def max_orders_per_day(self) -> int:
        """Max orders per day"""
        return self._get('order_limits.max_orders_per_day', 10000)

    # Price Bands
    @property
    def options_max_price(self) -> float:
        """Max option price"""
        return self._get('price_bands.options_max_price', 10000.0)

    @property
    def futures_max_price(self) -> float:
        """Max futures price"""
        return self._get('price_bands.futures_max_price', 50000.0)

    @property
    def daily_circuit_limit(self) -> float:
        """Daily circuit limit percentage"""
        return self._get('price_bands.daily_circuit_limit', 20.0)

    # Margins
    @property
    def span_margin_multiplier(self) -> float:
        """SPAN margin multiplier"""
        return self._get('margins.span_margin_multiplier', 1.0)

    @property
    def exposure_margin_multiplier(self) -> float:
        """Exposure margin multiplier"""
        return self._get('margins.exposure_margin_multiplier', 0.03)

    @property
    def min_margin_per_lot(self) -> float:
        """Minimum margin per lot"""
        return self._get('margins.min_margin_per_lot', 50000.0)

    def validate_order_value(self, order_value: float) -> bool:
        """Validate order value against NSE limits"""
        return order_value <= self.max_order_value

    def validate_order_quantity(self, quantity: int) -> bool:
        """Validate order quantity against NSE limits"""
        return quantity <= self.max_order_quantity

    def validate_position_size(self, quantity: int, instrument_type: str = 'options') -> bool:
        """
        Validate position size against NSE limits.

        Args:
            quantity: Position quantity
            instrument_type: 'options' or 'futures'

        Returns:
            True if within limits, False otherwise
        """
        if instrument_type == 'options':
            return quantity <= self.nifty_options_max_position_per_client
        elif instrument_type == 'futures':
            return quantity <= self.nifty_futures_max_position_per_client
        return False


# ================================================================================
# TIMESCALEDB CONFIG
# ================================================================================
class TimescaleDBConfig(BaseConfigManager):
    """TimescaleDB configuration for persistent trading state storage"""

    def __init__(self):
        super().__init__('TimescaleDB')

    # Connection Settings
    @property
    def host(self) -> str:
        """Database host"""
        return self._get('connection.host', 'localhost')

    @property
    def port(self) -> int:
        """Database port"""
        return self._get('connection.port', 5432)

    @property
    def database(self) -> str:
        """Database name"""
        return self._get('connection.database', 'trading_state')

    @property
    def user(self) -> str:
        """Database user"""
        return self._get('connection.user', 'trading_user')

    @property
    def password(self) -> str:
        """Database password"""
        return self._get('connection.password', 'TradingSecure2024!')

    @property
    def schema(self) -> str:
        """PostgreSQL schema"""
        return self._get('connection.schema', 'public')

    @property
    def min_connections(self) -> int:
        """Minimum connections in pool"""
        return self._get('connection.min_connections', 1)

    @property
    def max_connections(self) -> int:
        """Maximum connections in pool"""
        return self._get('connection.max_connections', 10)

    @property
    def connection_timeout(self) -> int:
        """Connection timeout in seconds"""
        return self._get('connection.connection_timeout', 5)

    @property
    def command_timeout(self) -> int:
        """Command execution timeout in seconds"""
        return self._get('connection.command_timeout', 30)

    # Feature Flags
    @property
    def enabled(self) -> bool:
        """Whether TimescaleDB integration is enabled"""
        return self._get('features.enabled', True)

    @property
    def enable_position_tracking(self) -> bool:
        """Track position entries/exits"""
        return self._get('features.enable_position_tracking', True)

    @property
    def enable_order_history(self) -> bool:
        """Log order executions"""
        return self._get('features.enable_order_history', True)

    @property
    def enable_signal_history(self) -> bool:
        """Log strategy signals"""
        return self._get('features.enable_signal_history', True)

    @property
    def enable_pnl_tracking(self) -> bool:
        """Calculate and store P&L"""
        return self._get('features.enable_pnl_tracking', True)

    @property
    def enable_state_snapshots(self) -> bool:
        """Periodic state snapshots for recovery"""
        return self._get('features.enable_state_snapshots', True)

    @property
    def graceful_degradation(self) -> bool:
        """Continue trading if DB fails"""
        return self._get('features.graceful_degradation', True)

    # Persistence Settings
    @property
    def save_on_entry(self) -> bool:
        """Save position immediately on entry"""
        return self._get('persistence.save_on_entry', True)

    @property
    def save_on_exit(self) -> bool:
        """Update position immediately on exit"""
        return self._get('persistence.save_on_exit', True)

    @property
    def save_interval(self) -> int:
        """Auto-save interval in seconds"""
        return self._get('persistence.save_interval', 10)

    @property
    def batch_size(self) -> int:
        """Batch insert size for performance"""
        return self._get('persistence.batch_size', 100)

    @property
    def retry_on_failure(self) -> bool:
        """Retry failed DB operations"""
        return self._get('persistence.retry_on_failure', True)

    @property
    def max_retries(self) -> int:
        """Maximum retry attempts"""
        return self._get('persistence.max_retries', 3)

    # Performance Settings
    @property
    def use_connection_pool(self) -> bool:
        """Use connection pooling"""
        return self._get('performance.use_connection_pool', True)

    @property
    def enable_prepared_statements(self) -> bool:
        """Use prepared statements for speed"""
        return self._get('performance.enable_prepared_statements', True)

    @property
    def enable_compression(self) -> bool:
        """Enable TimescaleDB compression"""
        return self._get('performance.enable_compression', True)

    @property
    def compression_after_days(self) -> int:
        """Compress data older than N days"""
        return self._get('performance.compression_after_days', 7)

    @property
    def retention_days(self) -> int:
        """Delete data older than N days"""
        return self._get('performance.retention_days', 90)

    # Logging
    @property
    def enable_query_logging(self) -> bool:
        """Log all SQL queries (debug only)"""
        return self._get('logging.enable_query_logging', False)

    @property
    def log_slow_queries(self) -> bool:
        """Log queries taking > threshold"""
        return self._get('logging.log_slow_queries', True)

    @property
    def slow_query_threshold_ms(self) -> int:
        """Log queries slower than N ms"""
        return self._get('logging.slow_query_threshold_ms', 100)

    @property
    def log_connection_events(self) -> bool:
        """Log connect/disconnect events"""
        return self._get('logging.log_connection_events', True)

    def get_connection_string(self) -> str:
        """Get PostgreSQL connection string"""
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.database}"

    def get_connection_params(self) -> dict:
        """
        Get connection parameters as dictionary for psycopg2.

        Returns:
            dict: Connection parameters
        """
        return {
            'host': self.host,
            'port': self.port,
            'database': self.database,
            'user': self.user,
            'password': self.password,
            'connect_timeout': self.connection_timeout,
            'options': f'-c search_path={self.schema}'
        }


# ================================================================================
# CONVENIENCE FUNCTION TO GET ALL CONFIGS
# ================================================================================
def get_all_configs() -> Dict[str, BaseConfigManager]:
    """
    Get all config manager instances.

    Returns:
        Dictionary of config manager instances
    """
    return {
        'redis': RedisConfig(),
        'redis_api': RedisAPIConfig(),
        'xts_api': XTSAPIConfig(),
        'strategy': StrategyConfig(),
        'oms': OMSConfig(),
        'execution': ExecutionConfig(),
        'position': PositionConfig(),
        'rms': RMSConfig(),
        'monitoring': MonitoringConfig(),
        'logging': LoggingConfig(),
        'nse_timing': NSEMarketTimingConfig(),
        'nse_holidays': NSEMarketHolidaysConfig(),
        'nse_limits': NSELimitsConfig(),
        'timescaledb': TimescaleDBConfig()
    }


# ================================================================================
# SINGLETON INSTANCES FOR CONVENIENT IMPORT
# ================================================================================
redis_config = RedisConfig()
redis_api_config = RedisAPIConfig()
xts_api_config = XTSAPIConfig()
strategy_config = StrategyConfig()
oms_config = OMSConfig()
execution_config = ExecutionConfig()
position_config = PositionConfig()
rms_config = RMSConfig()
monitoring_config = MonitoringConfig()
logging_config = LoggingConfig()
nse_timing_config = NSEMarketTimingConfig()
nse_holidays_config = NSEMarketHolidaysConfig()
nse_limits_config = NSELimitsConfig()
timescaledb_config = TimescaleDBConfig()


# ================================================================================
# TESTING
# ================================================================================
if __name__ == "__main__":
    print("=" * 80)
    print("CONFIG MANAGERS TEST")
    print("=" * 80)

    # Test Redis Config
    print("\n[Redis Config]")
    redis = RedisConfig()
    print(f"  Host: {redis.host}")
    print(f"  Port: {redis.port}")
    print(f"  DB: {redis.db}")
    print(f"  Use Streams: {redis.use_streams}")

    # Test Redis API Config
    print("\n[Redis API Config]")
    redis_api = RedisAPIConfig()
    print(f"  Ticks Channel: {redis_api.ticks_channel}")
    print(f"  Signals Stream: {redis_api.signals_stream}")
    print(f"  Consumer Group: {redis_api.consumer_group}")

    # Test XTS API Config
    print("\n[XTS API Config]")
    xts = XTSAPIConfig()
    print(f"  Interactive URL: {xts.interactive_url}")
    print(f"  Market Data URL: {xts.market_data_url}")
    print(f"  Session Timeout: {xts.session_timeout}s")

    # Test Strategy Config
    print("\n[Strategy Config]")
    strat = StrategyConfig()
    print(f"  Name: {strat.name}")
    print(f"  Type: {strat.type}")
    print(f"  Min Spread: {strat.min_spread_threshold}")
    print(f"  Profit Target: {strat.profit_target}")

    # Test RMS Config
    print("\n[RMS Config]")
    rms = RMSConfig()
    print(f"  Max Daily Loss: {rms.max_daily_loss}")
    print(f"  Kill Switch Enabled: {rms.kill_switch_enabled}")
    print(f"  Critical Loss Threshold: {rms.ks_critical_loss_threshold}")

    # Test OMS Config
    print("\n[OMS Config]")
    oms = OMSConfig()
    print(f"  Order Type: {oms.order_type}")
    print(f"  Max Retries: {oms.max_retries}")
    print(f"  Tick Processing Mode: {oms.tick_processing_mode}")

    print("\n" + "=" * 80)
    print("✅ All config managers working correctly!")
    print("=" * 80)
