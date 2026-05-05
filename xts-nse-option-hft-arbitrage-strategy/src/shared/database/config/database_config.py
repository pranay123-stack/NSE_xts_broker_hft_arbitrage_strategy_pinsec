"""
Database Configuration
======================
Configuration loader for TimescaleDB connection settings.
Loads from YAML config file with environment variable override.
"""

import os
from pathlib import Path
from typing import Optional, Dict, Any
import yaml


# Project root (3 levels up from this file)
PROJECT_ROOT = Path(__file__).parent.parent.parent.parent.parent
CONFIG_FILE = PROJECT_ROOT / "config_files" / "timescaledb.yaml"


def _load_yaml_config() -> Dict[str, Any]:
    """Load TimescaleDB config from YAML file"""
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, 'r') as f:
            return yaml.safe_load(f) or {}
    return {}


class DatabaseConfig:
    """
    Database configuration loader

    Priority order:
    1. Environment variables (highest)
    2. YAML config file
    3. Defaults (lowest)

    Usage:
        config = DatabaseConfig()
        print(f"Connecting to {config.host}:{config.port}/{config.database}")

        # Or get as dict for ConnectionPool
        pool_config = config.to_pool_config()
    """

    def __init__(self):
        """Load database configuration from YAML and environment"""
        # Load YAML config
        yaml_config = _load_yaml_config()
        conn_config = yaml_config.get('connection', {})

        # Load with priority: env > yaml > defaults
        self.host = os.getenv('TIMESCALE_HOST', conn_config.get('host', 'localhost'))
        self.port = int(os.getenv('TIMESCALE_PORT', conn_config.get('port', 5432)))
        self.database = os.getenv('TIMESCALE_DATABASE', conn_config.get('database', 'trading_state'))
        self.user = os.getenv('TIMESCALE_USER', conn_config.get('user', 'trading_user'))
        self.password = os.getenv('TIMESCALE_PASSWORD', conn_config.get('password', 'trading_secure_2024'))
        self.min_connections = int(os.getenv('TIMESCALE_MIN_CONNECTIONS', conn_config.get('min_connections', 8)))
        self.max_connections = int(os.getenv('TIMESCALE_MAX_CONNECTIONS', conn_config.get('max_connections', 25)))
        self.default_timeout_ms = int(conn_config.get('default_timeout_ms', 500))

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary (password masked)"""
        return {
            'host': self.host,
            'port': self.port,
            'database': self.database,
            'user': self.user,
            'password': '***',  # Masked for logging
            'min_connections': self.min_connections,
            'max_connections': self.max_connections
        }

    def to_pool_config(self) -> Dict[str, Any]:
        """Get configuration dict for ConnectionPool"""
        return {
            'host': self.host,
            'port': self.port,
            'database': self.database,
            'user': self.user,
            'password': self.password,
            'min_connections': self.min_connections,
            'max_connections': self.max_connections,
            'default_timeout_ms': self.default_timeout_ms
        }

    def get_connection_string(self, mask_password: bool = True) -> str:
        """
        Get PostgreSQL connection string

        Args:
            mask_password: Whether to mask password in output

        Returns:
            Connection string
        """
        pwd = '***' if mask_password else self.password
        return f"postgresql://{self.user}:{pwd}@{self.host}:{self.port}/{self.database}"

    def __repr__(self) -> str:
        return f"DatabaseConfig({self.get_connection_string()})"


# Singleton instance
_config_instance: Optional[DatabaseConfig] = None


def get_database_config() -> DatabaseConfig:
    """
    Get singleton database configuration

    Returns:
        DatabaseConfig instance
    """
    global _config_instance
    if _config_instance is None:
        _config_instance = DatabaseConfig()
    return _config_instance


__all__ = ['DatabaseConfig', 'get_database_config']
