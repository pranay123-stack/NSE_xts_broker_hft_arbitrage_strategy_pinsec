#!/bin/bash
# ============================================================================
# TimescaleDB Setup Script - XTS HFT System
# ============================================================================
# Run with: sudo ./scripts/setup_timescaledb.sh
# ============================================================================

set -e

echo "============================================"
echo "  TimescaleDB Setup for XTS HFT System"
echo "============================================"

# Configuration
DB_NAME="trading_state"
DB_USER="trading_user"
DB_PASSWORD="trading_secure_2024"

# Check if running as root or with sudo
if [ "$EUID" -ne 0 ]; then
    echo "Please run with sudo: sudo ./scripts/setup_timescaledb.sh"
    exit 1
fi

# Check if PostgreSQL is running
if ! systemctl is-active --quiet postgresql; then
    echo "Starting PostgreSQL..."
    systemctl start postgresql
fi

echo ""
echo "1. Creating database user: $DB_USER"
sudo -u postgres psql -c "DO \$\$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '$DB_USER') THEN
        CREATE USER $DB_USER WITH PASSWORD '$DB_PASSWORD';
    ELSE
        ALTER USER $DB_USER WITH PASSWORD '$DB_PASSWORD';
    END IF;
END
\$\$;"

echo ""
echo "2. Creating database: $DB_NAME"
sudo -u postgres psql -c "SELECT 'exists' FROM pg_database WHERE datname = '$DB_NAME'" | grep -q exists || \
    sudo -u postgres psql -c "CREATE DATABASE $DB_NAME OWNER $DB_USER;"

echo ""
echo "3. Granting privileges"
sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE $DB_NAME TO $DB_USER;"
sudo -u postgres psql -d $DB_NAME -c "GRANT ALL ON SCHEMA public TO $DB_USER;"
sudo -u postgres psql -d $DB_NAME -c "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO $DB_USER;"
sudo -u postgres psql -d $DB_NAME -c "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO $DB_USER;"

echo ""
echo "4. Installing TimescaleDB extension"
sudo -u postgres psql -d $DB_NAME -c "CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;"

echo ""
echo "5. Verifying connection..."
PGPASSWORD=$DB_PASSWORD psql -h localhost -U $DB_USER -d $DB_NAME -c "SELECT version();" && echo "Connection successful!" || echo "Connection failed!"

echo ""
echo "============================================"
echo "  Setup Complete!"
echo "============================================"
echo ""
echo "Connection details:"
echo "  Host:     localhost"
echo "  Port:     5432"
echo "  Database: $DB_NAME"
echo "  User:     $DB_USER"
echo "  Password: $DB_PASSWORD"
echo ""
echo "To initialize schema, run:"
echo "  PGPASSWORD=$DB_PASSWORD psql -h localhost -U $DB_USER -d $DB_NAME -f src/shared/database/schema/init_schema.sql"
echo ""
