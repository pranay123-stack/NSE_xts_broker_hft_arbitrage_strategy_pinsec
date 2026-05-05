#!/bin/bash
# ================================================================================
# XTS HFT SYSTEM - UNIFIED RESET SCRIPT
# ================================================================================
# Reset system components with flags
#
# Usage:
#   ./reset.sh <component> [options]
#
# Components:
#   all            - Reset everything (Redis + TimescaleDB + Processes)
#   redis          - Reset Redis (flush all data, recreate streams)
#   timescaledb    - Reset TimescaleDB (truncate tables)
#   processes      - Kill all running processes
#   streams        - Reset Redis streams only
#   positions      - Clear position data only
#   orders         - Clear order data only
#   logs           - Clear log files
#
# Options:
#   -f, --force    Skip confirmation prompts
#   -k, --keep-config  Keep configuration data
#   -h, --help     Show this help
#
# Examples:
#   ./reset.sh redis                    # Reset Redis
#   ./reset.sh all -f                   # Force reset everything
#   ./reset.sh streams                  # Reset streams only
#   ./reset.sh timescaledb --keep-config  # Reset DB but keep config
# ================================================================================

set -e

# Script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'
BOLD='\033[1m'

# Default values
COMPONENT=""
FORCE=false
KEEP_CONFIG=false

# Redis settings
REDIS_HOST="${REDIS_HOST:-localhost}"
REDIS_PORT="${REDIS_PORT:-6379}"

# TimescaleDB settings
TSDB_HOST="${TSDB_HOST:-localhost}"
TSDB_PORT="${TSDB_PORT:-5432}"
TSDB_DB="${TSDB_DB:-xts_hft}"
TSDB_USER="${TSDB_USER:-postgres}"

# Help function
show_help() {
    echo -e "${CYAN}================================================================${NC}"
    echo -e "${CYAN}XTS HFT SYSTEM - RESET${NC}"
    echo -e "${CYAN}================================================================${NC}"
    echo ""
    echo -e "${GREEN}Usage:${NC} ./reset.sh <component> [options]"
    echo ""
    echo -e "${GREEN}Components:${NC}"
    echo "  all            Reset everything (Redis + TimescaleDB + Processes)"
    echo "  redis          Reset Redis (flush all data, recreate streams)"
    echo "  timescaledb    Reset TimescaleDB (truncate tables)"
    echo "  processes      Kill all running processes"
    echo "  streams        Reset Redis streams only"
    echo "  positions      Clear position data only"
    echo "  orders         Clear order data only"
    echo "  logs           Clear log files"
    echo ""
    echo -e "${GREEN}Options:${NC}"
    echo "  -f, --force        Skip confirmation prompts"
    echo "  -k, --keep-config  Keep configuration data"
    echo "  -h, --help         Show this help"
    echo ""
    echo -e "${GREEN}Examples:${NC}"
    echo "  ./reset.sh redis                      # Reset Redis"
    echo "  ./reset.sh all -f                     # Force reset all"
    echo "  ./reset.sh timescaledb --keep-config  # Reset DB, keep config"
    echo ""
}

# Parse arguments
parse_args() {
    if [ $# -eq 0 ]; then
        show_help
        exit 0
    fi

    COMPONENT="$1"
    shift

    while [[ $# -gt 0 ]]; do
        case $1 in
            -f|--force)
                FORCE=true
                shift
                ;;
            -k|--keep-config)
                KEEP_CONFIG=true
                shift
                ;;
            -h|--help)
                show_help
                exit 0
                ;;
            *)
                echo -e "${RED}Unknown option: $1${NC}"
                exit 1
                ;;
        esac
    done
}

# Confirm action
confirm() {
    local message="$1"
    if [ "$FORCE" = true ]; then
        return 0
    fi

    echo -e "${YELLOW}WARNING: $message${NC}"
    read -p "Are you sure? (yes/no): " response
    if [ "$response" != "yes" ]; then
        echo "Aborted."
        exit 0
    fi
}

# Header
print_header() {
    local title="$1"
    echo -e "${CYAN}================================================================${NC}"
    echo -e "${CYAN}${BOLD}$title${NC}"
    echo -e "${CYAN}================================================================${NC}"
}

# Reset processes
reset_processes() {
    print_header "KILLING ALL PROCESSES"

    local processes=("market_data_process" "strategy_process" "oms_process" "rms_process" "execution_process" "position_manager_process")

    for proc in "${processes[@]}"; do
        local pids=$(pgrep -f "python.*${proc}" 2>/dev/null || true)
        if [ -n "$pids" ]; then
            echo -e "Killing ${proc}..."
            kill $pids 2>/dev/null || true
            sleep 0.5
            # Force kill if still running
            pids=$(pgrep -f "python.*${proc}" 2>/dev/null || true)
            if [ -n "$pids" ]; then
                kill -9 $pids 2>/dev/null || true
            fi
            echo -e "  ${GREEN}Killed${NC}"
        else
            echo -e "  ${proc}: not running"
        fi
    done

    # Clean up PID files
    rm -f "$PROJECT_ROOT/logs/"*.pid 2>/dev/null || true

    echo -e "${GREEN}All processes killed${NC}"
    echo ""
}

# Reset Redis
reset_redis() {
    print_header "RESETTING REDIS"

    if ! redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" ping > /dev/null 2>&1; then
        echo -e "${RED}Redis is not running!${NC}"
        return 1
    fi

    confirm "This will delete ALL Redis data!"

    echo "Flushing Redis database..."
    redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" FLUSHDB

    echo "Creating streams..."
    local streams=(
        "xts:ticks"
        "xts:signals"
        "xts:subscriptions"
        "xts:execution_requests"
        "xts:execution_responses"
        "xts:risk_requests"
        "xts:risk_responses"
        "xts:position_updates"
        "xts:strategy_updates"
    )

    for stream in "${streams[@]}"; do
        redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" XGROUP CREATE "$stream" "default_group" '$' MKSTREAM 2>/dev/null || true
        echo "  Created: $stream"
    done

    echo "Creating consumer groups..."
    local groups=(
        "xts:ticks:strategy_group"
        "xts:signals:oms_group"
        "xts:execution_requests:execution_group"
        "xts:execution_responses:oms_group"
        "xts:risk_requests:rms_group"
        "xts:risk_responses:oms_group"
    )

    for group in "${groups[@]}"; do
        local stream=$(echo "$group" | cut -d: -f1-2)
        local grp=$(echo "$group" | cut -d: -f3)
        redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" XGROUP CREATE "$stream" "$grp" '$' MKSTREAM 2>/dev/null || true
        echo "  Created group: $grp on $stream"
    done

    # Initialize empty hashes
    redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" HSET "xts:positions:open" "_init" "0" > /dev/null
    redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" HDEL "xts:positions:open" "_init" > /dev/null
    redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" SET "xts:kill_switch" "0" > /dev/null

    echo -e "${GREEN}Redis reset complete${NC}"
    echo ""
}

# Reset streams only
reset_streams() {
    print_header "RESETTING REDIS STREAMS"

    if ! redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" ping > /dev/null 2>&1; then
        echo -e "${RED}Redis is not running!${NC}"
        return 1
    fi

    confirm "This will delete ALL stream data!"

    local streams=(
        "xts:ticks"
        "xts:signals"
        "xts:subscriptions"
        "xts:execution_requests"
        "xts:execution_responses"
        "xts:risk_requests"
        "xts:risk_responses"
        "xts:position_updates"
        "xts:strategy_updates"
    )

    for stream in "${streams[@]}"; do
        redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" DEL "$stream" > /dev/null 2>&1 || true
        redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" XGROUP CREATE "$stream" "default_group" '$' MKSTREAM 2>/dev/null || true
        echo "  Reset: $stream"
    done

    echo -e "${GREEN}Streams reset complete${NC}"
    echo ""
}

# Reset positions
reset_positions() {
    print_header "RESETTING POSITIONS"

    confirm "This will delete ALL position data!"

    # Redis
    if redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" ping > /dev/null 2>&1; then
        echo "Clearing Redis positions..."
        redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" DEL "xts:positions:open" > /dev/null
        redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" DEL "xts:positions:summary" > /dev/null
        redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" DEL "xts:pnl:today" > /dev/null
        redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" KEYS "xts:position:*" | xargs -r redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" DEL 2>/dev/null || true
        echo -e "  ${GREEN}Redis positions cleared${NC}"
    fi

    echo -e "${GREEN}Positions reset complete${NC}"
    echo ""
}

# Reset orders
reset_orders() {
    print_header "RESETTING ORDERS"

    confirm "This will delete ALL order data!"

    # Redis
    if redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" ping > /dev/null 2>&1; then
        echo "Clearing Redis orders..."
        redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" DEL "xts:orders:active" > /dev/null
        redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" DEL "xts:orders:pending" > /dev/null
        redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" DEL "xts:fills:recent" > /dev/null
        redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" KEYS "xts:order:*" | xargs -r redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" DEL 2>/dev/null || true
        echo -e "  ${GREEN}Redis orders cleared${NC}"
    fi

    echo -e "${GREEN}Orders reset complete${NC}"
    echo ""
}

# Reset TimescaleDB
reset_timescaledb() {
    print_header "RESETTING TIMESCALEDB"

    confirm "This will delete ALL TimescaleDB data!"

    if ! PGPASSWORD="${TSDB_PASS:-}" psql -h "$TSDB_HOST" -p "$TSDB_PORT" -U "$TSDB_USER" -d "$TSDB_DB" -c "SELECT 1" > /dev/null 2>&1; then
        echo -e "${RED}TimescaleDB is not accessible!${NC}"
        return 1
    fi

    echo "Truncating tables..."

    local tables=("orders" "trades" "positions" "signals" "ticks" "audit_log")

    for table in "${tables[@]}"; do
        PGPASSWORD="${TSDB_PASS:-}" psql -h "$TSDB_HOST" -p "$TSDB_PORT" -U "$TSDB_USER" -d "$TSDB_DB" -c "TRUNCATE TABLE $table CASCADE;" 2>/dev/null || echo "  Table $table not found (skipped)"
        echo "  Truncated: $table"
    done

    echo -e "${GREEN}TimescaleDB reset complete${NC}"
    echo ""
}

# Reset logs
reset_logs() {
    print_header "RESETTING LOGS"

    confirm "This will delete ALL log files!"

    local log_dir="$PROJECT_ROOT/logs"

    if [ -d "$log_dir" ]; then
        echo "Clearing log files..."
        rm -f "$log_dir"/*.log 2>/dev/null || true
        rm -f "$log_dir"/*.pid 2>/dev/null || true
        echo -e "  ${GREEN}Logs cleared${NC}"
    else
        echo "  Log directory not found"
    fi

    echo -e "${GREEN}Logs reset complete${NC}"
    echo ""
}

# Reset all
reset_all() {
    print_header "RESETTING ENTIRE SYSTEM"

    confirm "This will reset EVERYTHING (processes, Redis, TimescaleDB, logs)!"

    reset_processes
    reset_redis
    reset_timescaledb
    reset_logs

    echo -e "${GREEN}================================================================${NC}"
    echo -e "${GREEN}FULL SYSTEM RESET COMPLETE${NC}"
    echo -e "${GREEN}================================================================${NC}"
}

# Main
main() {
    parse_args "$@"

    case $COMPONENT in
        all)         reset_all ;;
        redis)       reset_redis ;;
        timescaledb) reset_timescaledb ;;
        processes)   reset_processes ;;
        streams)     reset_streams ;;
        positions)   reset_positions ;;
        orders)      reset_orders ;;
        logs)        reset_logs ;;
        *)
            echo -e "${RED}Unknown component: $COMPONENT${NC}"
            show_help
            exit 1
            ;;
    esac
}

main "$@"
