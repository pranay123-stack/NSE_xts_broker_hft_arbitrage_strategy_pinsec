"""
================================================================================
CONFIGURATION LOADER
================================================================================
Loads and parses configuration from multiple YAML files in config_files/ directory.

Usage:
    from src.shared.config.config_loader import Config

    # Access settings
    expiry = Config.instrument.expiry
    api_key = Config.xts_api.market_data.API_KEY
    max_loss = Config.rms_settings.pnl_limits.max_daily_loss
================================================================================
"""

import yaml
from pathlib import Path
from typing import Any, Dict, List
import os

from src.shared.error_management import (
    ConfigException,
    ConfigNotFoundException,
    ConfigInvalidException,
    log_exception,
)


def deep_merge(base: dict, override: dict) -> dict:
    """
    Deep merge two dictionaries. Override values take precedence.

    Args:
        base: Base dictionary
        override: Dictionary with values to override

    Returns:
        Merged dictionary
    """
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


class ConfigDict(dict):
    """
    Dictionary that allows dot notation access.

    Example:
        config = ConfigDict({'a': {'b': 1}})
        print(config.a.b)  # Returns 1
    """
    def __getattr__(self, key):
        try:
            value = self[key]
            if isinstance(value, dict):
                return ConfigDict(value)
            return value
        except KeyError:
            raise AttributeError(f"Configuration key '{key}' not found")

    def __setattr__(self, key, value):
        self[key] = value

    def __delattr__(self, key):
        try:
            del self[key]
        except KeyError:
            raise AttributeError(f"Configuration key '{key}' not found")


class ConfigLoader:
    """
    Loads and manages configuration from multiple YAML files in config_files/ directory.
    """

    def __init__(self, config_path: str = None):
        """
        Initialize configuration loader.

        Args:
            config_path: Path to config_files directory (optional)
        """
        # config_loader.py is at src/shared/config/config_loader.py
        self.project_root = Path(__file__).parent.parent.parent.parent
        self.config_files_dir = self.project_root / "config_files"

        if config_path is None:
            config_path = self.config_files_dir

        self.config_path = Path(config_path)
        self._config = None
        self._load_config()

    def _load_single_file(self, file_path: Path) -> dict:
        """Load a single YAML file and return as dict"""
        if not file_path.exists():
            raise ConfigNotFoundException(
                config_path=str(file_path),
                message=f"Configuration file not found: {file_path}"
            )

        try:
            with open(file_path, 'r') as f:
                raw_config = yaml.safe_load(f) or {}
        except yaml.YAMLError as e:
            raise ConfigInvalidException(
                config_path=str(file_path),
                validation_error=str(e),
                message=f"Invalid YAML in config file: {file_path}"
            )

        # Remove comment keys (keys starting with #)
        cleaned_config = {
            k: v for k, v in raw_config.items()
            if not k.startswith('#')
        }
        return cleaned_config

    def _load_config(self):
        """Load configuration from multiple YAML files in config_files/"""
        master_path = self.config_path / "master.yaml"

        if not master_path.exists():
            raise ConfigNotFoundException(
                config_path=str(master_path),
                message=f"Master config not found: {master_path}"
            )

        master_config = self._load_single_file(master_path)
        config_files = master_config.get('config_files', [])

        merged_config = {}
        loaded_files = []

        for config_file in config_files:
            file_path = self.config_path / config_file
            if file_path.exists():
                file_config = self._load_single_file(file_path)
                merged_config = deep_merge(merged_config, file_config)
                loaded_files.append(config_file)
            else:
                print(f"Warning: Config file not found: {file_path}")

        # Store loaded files for debugging
        merged_config['_loaded_files'] = loaded_files

        self._config = ConfigDict(merged_config)
        print(f"Config loaded from {len(loaded_files)} files")

    def reload(self):
        """Reload configuration from file"""
        self._load_config()

    def get(self, key_path: str, default=None):
        """
        Get configuration value by dot-separated path.

        Args:
            key_path: Dot-separated path (e.g., 'trading.instrument.expiry')
            default: Default value if key not found

        Returns:
            Configuration value or default

        Example:
            expiry = config.get('trading.instrument.expiry')
            api_key = config.get('xts_api.market_data.API_KEY')
        """
        keys = key_path.split('.')
        value = self._config

        try:
            for key in keys:
                value = value[key]
            return value
        except (KeyError, TypeError):
            return default

    def set(self, key_path: str, value: Any):
        """
        Set configuration value by dot-separated path.

        Args:
            key_path: Dot-separated path
            value: Value to set
        """
        keys = key_path.split('.')
        config = self._config

        # Navigate to the parent
        for key in keys[:-1]:
            if key not in config:
                config[key] = {}
            config = config[key]

        # Set the value
        config[keys[-1]] = value

    def save(self, output_path: str = None):
        """
        Save configuration back to YAML file.

        Args:
            output_path: Path to save file (optional, defaults to original path)
        """
        save_path = Path(output_path) if output_path else self.config_path

        with open(save_path, 'w') as f:
            yaml.dump(dict(self._config), f, default_flow_style=False, sort_keys=False)

    def __getattr__(self, key):
        """Allow dot notation access to config"""
        return getattr(self._config, key)

    def to_dict(self) -> Dict:
        """Convert configuration to dictionary"""
        return dict(self._config)

    def validate(self) -> bool:
        """
        Validate configuration.

        Returns:
            True if valid, False otherwise
        """
        issues = []

        # Check required sections
        required_sections = ['xts_api', 'redis', 'trading', 'risk', 'logging']
        for section in required_sections:
            if section not in self._config:
                issues.append(f"Missing required section: {section}")

        # Check trading configuration
        if 'trading' in self._config:
            trading = self._config['trading']
            if 'instrument' in trading:
                inst = trading['instrument']
                if not inst.get('expiry'):
                    issues.append("Missing trading.instrument.expiry")
                if not inst.get('name'):
                    issues.append("Missing trading.instrument.name")

        # Check API keys
        if 'xts_api' in self._config:
            for api_type in ['interactive', 'market_data']:
                if api_type in self._config['xts_api']:
                    api = self._config['xts_api'][api_type]
                    if not api.get('API_KEY'):
                        issues.append(f"Missing xts_api.{api_type}.API_KEY")
                    if not api.get('API_SECRET'):
                        issues.append(f"Missing xts_api.{api_type}.API_SECRET")

        # Print issues
        if issues:
            print("Configuration validation issues:")
            for issue in issues:
                print(f"  - {issue}")
            return False

        return True

    def print_summary(self):
        """Print configuration summary"""
        print("=" * 80)
        print("CONFIGURATION SUMMARY")
        print("=" * 80)
        print(f"Config Path: {self.config_path}")
        loaded_files = self.get('_loaded_files', [])
        print(f"Loaded Files: {len(loaded_files)}")
        for f in loaded_files:
            print(f"  - {f}")
        print("-" * 80)
        print(f"Environment: {self.get('environment.current', 'unknown')}")
        print(f"Paper Trading: {self.get('trading_mode.paper_trading', 'unknown')}")
        print(f"Instrument: {self.get('instrument.name', 'unknown')}")
        print(f"Expiry: {self.get('instrument.expiry', 'unknown')}")
        print(f"Futures ID: {self.get('instrument.futures_id', 'unknown')}")
        print(f"Lot Size: {self.get('instrument.lot_size', 'unknown')}")
        print(f"Quantity Per Lot: {self.get('instrument.quantity_per_lot', 'unknown')}")
        print(f"Strategy: {self.get('strategy.name', 'unknown')}")
        print(f"Max Daily Loss: {self.get('rms_settings.pnl_limits.max_daily_loss', 'unknown')}")
        print(f"Log Level: {self.get('logging_settings.level', 'unknown')}")
        print(f"Redis Host: {self.get('redis_settings.HOST', 'unknown')}")
        print("=" * 80)

    def get_loaded_files(self) -> List[str]:
        """Get list of loaded config files"""
        return self.get('_loaded_files', [])


# ================================================================================
# GLOBAL CONFIG INSTANCE
# ================================================================================
# Create a singleton configuration instance that can be imported anywhere
Config = ConfigLoader()


# ================================================================================
# BACKWARD COMPATIBILITY HELPERS
# ================================================================================
# These functions help maintain backward compatibility with old config structure

def get_xts_interactive_config() -> Dict:
    """Get XTS Interactive API config (backward compatible)"""
    return Config.xts_api.interactive

def get_xts_marketdata_config() -> Dict:
    """Get XTS Market Data API config (backward compatible)"""
    return Config.xts_api.market_data

def get_redis_config() -> Dict:
    """Get Redis config (backward compatible)"""
    return Config.redis

def get_trading_config() -> Dict:
    """Get trading config (backward compatible)"""
    return Config.trading

def get_risk_config() -> Dict:
    """Get risk config (backward compatible)"""
    return Config.risk.config

def get_logging_config() -> Dict:
    """Get logging config (backward compatible)"""
    return Config.logging


# ================================================================================
# CONVENIENT EXPORTS
# ================================================================================
# ================================================================================
# BACKWARD COMPATIBILITY LAYER
# ================================================================================
# Export commonly used configs for easy import
# These maintain dict-like access for backward compatibility
XTS_INTERACTIVE_CONFIG = Config.xts_api.interactive
XTS_MARKETDATA_CONFIG = Config.xts_api.market_data

# REDIS_CONFIG: Merge redis_settings and redis_api for backward compatibility
try:
    _redis_settings = dict(Config.redis_settings)
    _redis_api = dict(Config.redis_api)
    REDIS_CONFIG = ConfigDict({
        "HOST": _redis_settings.get("HOST", "localhost"),
        "PORT": _redis_settings.get("PORT", 6379),
        "DB": _redis_settings.get("DB", 0),
        "USE_STREAMS": _redis_settings.get("USE_STREAMS", True),
        "USE_PUBSUB_FOR_TICKS": _redis_settings.get("USE_PUBSUB_FOR_TICKS", True),
        "CHANNELS": _redis_api.get("CHANNELS", {}),
        "STREAMS": _redis_api.get("STREAMS", {})
    })
except AttributeError:
    # Fallback: try old structure
    REDIS_CONFIG = Config.redis if hasattr(Config._config, 'redis') else ConfigDict({})

# LOGGING_CONFIG
try:
    LOGGING_CONFIG = Config.logging_settings
except AttributeError:
    LOGGING_CONFIG = Config.logging if hasattr(Config._config, 'logging') else ConfigDict({})

# RISK_CONFIG
try:
    RISK_CONFIG = Config.rms_settings
except AttributeError:
    RISK_CONFIG = Config.risk if hasattr(Config._config, 'risk') else ConfigDict({})

# ================================================================================
# EXECUTION CONSTANTS (Backward Compatibility)
# ================================================================================
# These constants were previously in config.trading.execution module

EXECUTION_TIMEOUTS = {
    "LIMIT": 30,
    "MARKET": 5,
    "IOC": 10,
    "FOK": 5,
}

RETRY_SETTINGS = {
    "max_retries": 3,
    "retry_delay": 1,
    "backoff_multiplier": 2,
}

EXECUTION_STRATEGIES = {
    "ULTRA_AGGRESSIVE": {"fill_rate": 1.0, "slippage_factor": 0.0},
    "AGGRESSIVE": {"fill_rate": 0.95, "slippage_factor": 0.5},
    "NEUTRAL": {"fill_rate": 0.80, "slippage_factor": 0.2},
    "PASSIVE": {"fill_rate": 0.60, "slippage_factor": 0.0},
}

PEGGING_CONFIG = {
    "update_frequency": 0.1,  # seconds
    "max_deviation": 2.0,  # points
}

SMART_EXECUTION = {
    "enable_smart_routing": True,
    "enable_adaptive_slicing": True,
    "min_slice_size": 10,
}

LATENCY_MONITORING = {
    "enable": True,
    "warn_threshold_ms": 100,
    "error_threshold_ms": 500,
}

try:
    # Try new structure first (oms.paper_trading.enabled)
    _paper_trading_enabled = Config.oms.paper_trading.enabled
except (AttributeError, KeyError):
    try:
        # Fallback to old structure (environment.paper_trading)
        _paper_trading_enabled = Config.environment.paper_trading
    except (AttributeError, KeyError):
        _paper_trading_enabled = True

try:
    _simulated_fill_delay = Config.oms.paper_trading.simulated_fill_delay
except (AttributeError, KeyError):
    _simulated_fill_delay = 0.1

PAPER_TRADING = {
    "enabled": _paper_trading_enabled,
    "simulated_fill_delay": _simulated_fill_delay,
}

ORDER_TYPES = ["LIMIT", "MARKET", "IOC", "FOK", "PEGGED"]

EXECUTION_MODES = ["ULTRA_AGGRESSIVE", "AGGRESSIVE", "NEUTRAL", "PASSIVE"]

def get_timeout_for_order_type(order_type: str) -> int:
    """Get timeout for order type"""
    return EXECUTION_TIMEOUTS.get(order_type, 30)

def get_execution_mode_config(mode: str) -> dict:
    """Get execution mode configuration"""
    return EXECUTION_STRATEGIES.get(mode, EXECUTION_STRATEGIES["NEUTRAL"])


# ================================================================================
# RISK MANAGEMENT CONSTANTS (Backward Compatibility)
# ================================================================================
# These constants were previously in config.risk.manager and config.risk.pre_trade modules

# Get risk config with fallbacks
try:
    _max_daily_loss = Config.risk.loss_limits.MAX_DAILY_LOSS
    _max_positions = Config.risk.position_limits.MAX_POSITIONS
    _max_position_value = Config.risk.position_limits.MAX_POSITION_VALUE
    _max_open_orders = Config.risk.position_limits.MAX_OPEN_ORDERS
except (AttributeError, KeyError):
    _max_daily_loss = -5000.0
    _max_positions = 10
    _max_position_value = 500000.0
    _max_open_orders = 20

KILL_SWITCH_CONFIG = {
    "enabled": True,
    "max_daily_loss": _max_daily_loss,
    "max_position_size": _max_positions,
    "max_order_value": _max_position_value,
}

# Position limit constants
POSITION_LIMITS = {
    "MAX_POSITION_SIZE": _max_positions,
    "MAX_OPEN_POSITIONS": _max_positions,
    "MAX_ORDER_VALUE": _max_position_value,
}

# Kill switch triggers
KILL_SWITCH_TRIGGERS = {
    "MAX_DAILY_LOSS": _max_daily_loss,
    "MAX_POSITION_SIZE": _max_positions,
    "MAX_ORDER_VALUE": _max_position_value,
    "MAX_DRAWDOWN_PCT": 10.0,  # 10% drawdown
    "CONSECUTIVE_LOSSES": 5,
    "MAX_LATENCY_MS": 1000,  # 1 second max latency
    "MAX_CONSECUTIVE_FAILURES": 10,  # Max consecutive order failures
}

# Connection monitoring
CONNECTION_MONITORING = {
    "max_reconnect_attempts": 5,
    "reconnect_delay": 5,
    "heartbeat_interval": 30,
    "connection_timeout": 10,
    "TIMEOUT_SECONDS": 30,  # Connection timeout in seconds
}

def should_trigger_on_failures(failure_count: int, max_failures: int = 3) -> bool:
    """Check if failure count should trigger kill switch"""
    return failure_count >= max_failures

# Confirmation requirements
CONFIRMATION_REQUIREMENTS = {
    "require_double_confirm": False,
    "confirm_large_orders": True,
    "large_order_threshold": 50,  # lots
}

# State configuration
STATE_CONFIG = {
    "enable_state_persistence": True,
    "state_save_interval": 60,  # seconds
    "state_file": "logs/state/trading_state.json",
}

def get_lot_size(instrument: str = None) -> int:
    """Get lot size for instrument"""
    try:
        # Try new structure first
        return Config.instrument.lot_size
    except (AttributeError, KeyError):
        try:
            # Fallback to old structure
            return Config.trading.position.lot_size
        except (AttributeError, KeyError):
            return 1  # Default lot size

# Trading Safety Config
class TradingSafetyConfig:
    """Trading safety configuration (backward compatibility)"""
    def __init__(self):
        self.ENABLE_KILL_SWITCH = True
        self.MAX_DAILY_LOSS = _max_daily_loss
        self.MAX_POSITION_SIZE = _max_positions
        self.MAX_ORDER_VALUE = _max_position_value
        self.RISK_CHECKS_ENABLED = True

# Create singleton instance
TradingSafetyConfig = TradingSafetyConfig()


# ================================================================================
# TESTING
# ================================================================================
if __name__ == "__main__":
    # Print configuration summary
    Config.print_summary()

    # Validate configuration
    print("\nValidating configuration...")
    is_valid = Config.validate()

    if is_valid:
        print("✅ Configuration is valid!")
    else:
        print("❌ Configuration has issues!")

    # Example usage
    print("\nExample Usage:")
    print(f"  Expiry: {Config.trading.instrument.expiry}")
    print(f"  API Key: {Config.xts_api.market_data.API_KEY[:10]}...")
    print(f"  Max Loss: {Config.risk.loss_limits.MAX_DAILY_LOSS}")
    print(f"  Redis Host: {Config.redis.HOST}")
