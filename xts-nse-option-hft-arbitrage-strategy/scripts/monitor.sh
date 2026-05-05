#!/bin/bash
# ================================================================================
# XTS HFT SYSTEM - UNIFIED MONITORING SCRIPT
# ================================================================================
# Monitor system components with flags
#
# Usage:
#   ./monitor.sh <component> [options]
#
# Components:
#   all            - Monitor all components (dashboard view)
#   processes      - Process status (running/stopped)
#   redis          - Redis server stats and streams
#   timescaledb    - TimescaleDB connection and tables
#   orders         - Order book and pending orders
#   positions      - Open positions and P&L
#   margin         - Margin utilization
#   risk           - Risk metrics and limits
#   latency        - System latency metrics
#   streams        - Redis streams depth
#
# Options:
#   -w, --watch    Continuous monitoring (refresh every N seconds)
#   -j, --json     Output in JSON format
#   -v, --verbose  Verbose output with details
#   -h, --help     Show this help
#
# Examples:
#   ./monitor.sh all                     # Full dashboard
#   ./monitor.sh processes               # Check process status
#   ./monitor.sh redis -w 5              # Watch Redis (refresh 5s)
#   ./monitor.sh positions -v            # Verbose position info
#   ./monitor.sh orders --json           # Orders in JSON format
# ================================================================================

set -e

# Script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
MAGENTA='\033[0;35m'
NC='\033[0m'
BOLD='\033[1m'

# Default values
COMPONENT=""
WATCH_INTERVAL=0
JSON_OUTPUT=false
VERBOSE=false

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
    echo -e "${CYAN}XTS HFT SYSTEM - MONITORING${NC}"
    echo -e "${CYAN}================================================================${NC}"
    echo ""
    echo -e "${GREEN}Usage:${NC} ./monitor.sh <component> [options]"
    echo ""
    echo -e "${GREEN}Components:${NC}"
    echo "  all            Full system dashboard"
    echo "  processes      Process status (running/stopped)"
    echo "  redis          Redis server stats and streams"
    echo "  timescaledb    TimescaleDB status and tables"
    echo "  orders         Order book and pending orders"
    echo "  positions      Open positions and P&L"
    echo "  margin         Margin utilization"
    echo "  risk           Risk metrics and limits"
    echo "  latency        System latency metrics"
    echo "  streams        Redis streams depth"
    echo ""
    echo -e "${GREEN}Options:${NC}"
    echo "  -w, --watch <seconds>    Continuous monitoring"
    echo "  -j, --json               Output in JSON format"
    echo "  -v, --verbose            Verbose output"
    echo "  -h, --help               Show this help"
    echo ""
    echo -e "${GREEN}Examples:${NC}"
    echo "  ./monitor.sh all                     # Full dashboard"
    echo "  ./monitor.sh redis -w 5              # Watch Redis"
    echo "  ./monitor.sh positions -v            # Verbose positions"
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
            -w|--watch)
                WATCH_INTERVAL="$2"
                shift 2
                ;;
            -j|--json)
                JSON_OUTPUT=true
                shift
                ;;
            -v|--verbose)
                VERBOSE=true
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

# Header
print_header() {
    local title="$1"
    echo -e "${CYAN}================================================================${NC}"
    echo -e "${CYAN}${BOLD}$title${NC}"
    echo -e "${CYAN}================================================================${NC}"
    echo -e "Time: $(date '+%Y-%m-%d %H:%M:%S')"
    echo ""
}

# Monitor processes
monitor_processes() {
    print_header "PROCESS STATUS"

    local processes=("market_data_process" "strategy_process" "oms_process" "rms_process" "execution_process" "position_manager_process")

    printf "%-25s %-10s %-10s %-15s\n" "PROCESS" "STATUS" "PID" "UPTIME"
    echo "-------------------------------------------------------------"

    for proc in "${processes[@]}"; do
        local pid=$(pgrep -f "python.*${proc}" 2>/dev/null | head -1)
        if [ -n "$pid" ]; then
            local uptime=$(ps -o etime= -p "$pid" 2>/dev/null | tr -d ' ')
            printf "%-25s ${GREEN}%-10s${NC} %-10s %-15s\n" "$proc" "RUNNING" "$pid" "$uptime"
        else
            printf "%-25s ${RED}%-10s${NC} %-10s %-15s\n" "$proc" "STOPPED" "-" "-"
        fi
    done
    echo ""
}

# Monitor Redis
monitor_redis() {
    print_header "REDIS STATUS"

    # Check if Redis is running
    if ! redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" ping > /dev/null 2>&1; then
        echo -e "${RED}Redis is not running!${NC}"
        return
    fi

    echo -e "${GREEN}Redis is running${NC}"
    echo ""

    # Server info
    echo -e "${YELLOW}Server Info:${NC}"
    redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" INFO server 2>/dev/null | grep -E "redis_version|uptime_in_seconds|connected_clients" | sed 's/^/  /'
    echo ""

    # Memory info
    echo -e "${YELLOW}Memory:${NC}"
    redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" INFO memory 2>/dev/null | grep -E "used_memory_human|used_memory_peak_human|maxmemory_human" | sed 's/^/  /'
    echo ""

    # Stream lengths
    echo -e "${YELLOW}Stream Lengths:${NC}"
    local streams=("xts:ticks" "xts:signals" "xts:execution_requests" "xts:execution_responses" "xts:risk_requests" "xts:risk_responses" "xts:position_updates")
    for stream in "${streams[@]}"; do
        local len=$(redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" XLEN "$stream" 2>/dev/null || echo "0")
        printf "  %-30s %s\n" "$stream" "$len"
    done
    echo ""

    if [ "$VERBOSE" = true ]; then
        echo -e "${YELLOW}All Keys:${NC}"
        redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" KEYS "*" 2>/dev/null | head -20 | sed 's/^/  /'
        echo ""
    fi
}

# Monitor TimescaleDB
monitor_timescaledb() {
    print_header "TIMESCALEDB STATUS"

    # Check connection
    if ! PGPASSWORD="${TSDB_PASS:-}" psql -h "$TSDB_HOST" -p "$TSDB_PORT" -U "$TSDB_USER" -d "$TSDB_DB" -c "SELECT 1" > /dev/null 2>&1; then
        echo -e "${RED}TimescaleDB is not accessible!${NC}"
        echo "Check: Host=$TSDB_HOST Port=$TSDB_PORT DB=$TSDB_DB User=$TSDB_USER"
        return
    fi

    echo -e "${GREEN}TimescaleDB is connected${NC}"
    echo ""

    # Table sizes
    echo -e "${YELLOW}Table Sizes:${NC}"
    PGPASSWORD="${TSDB_PASS:-}" psql -h "$TSDB_HOST" -p "$TSDB_PORT" -U "$TSDB_USER" -d "$TSDB_DB" -c "
        SELECT
            tablename as table,
            pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) as size
        FROM pg_tables
        WHERE schemaname = 'public'
        ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC
        LIMIT 10;
    " 2>/dev/null || echo "  Unable to query tables"
    echo ""

    if [ "$VERBOSE" = true ]; then
        echo -e "${YELLOW}Recent Orders (last 10):${NC}"
        PGPASSWORD="${TSDB_PASS:-}" psql -h "$TSDB_HOST" -p "$TSDB_PORT" -U "$TSDB_USER" -d "$TSDB_DB" -c "
            SELECT order_id, status, side, quantity, price, created_at
            FROM orders
            ORDER BY created_at DESC
            LIMIT 10;
        " 2>/dev/null || echo "  No orders table or unable to query"
        echo ""
    fi
}

# Monitor Orders
monitor_orders() {
    print_header "ORDER STATUS"

    # Get from Redis
    echo -e "${YELLOW}Pending Orders (Redis):${NC}"
    local pending=$(redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" XLEN "xts:execution_requests" 2>/dev/null || echo "0")
    echo "  Pending execution requests: $pending"
    echo ""

    # Order book from Redis hash
    echo -e "${YELLOW}Order Book:${NC}"
    local orders=$(redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" HGETALL "xts:orders:active" 2>/dev/null)
    if [ -n "$orders" ]; then
        echo "$orders" | sed 's/^/  /'
    else
        echo "  No active orders"
    fi
    echo ""

    if [ "$VERBOSE" = true ]; then
        echo -e "${YELLOW}Recent Fills:${NC}"
        redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" LRANGE "xts:fills:recent" 0 9 2>/dev/null | sed 's/^/  /' || echo "  No recent fills"
        echo ""
    fi
}

# Monitor Positions
monitor_positions() {
    print_header "POSITION STATUS"

    echo -e "${YELLOW}Open Positions:${NC}"
    local positions=$(redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" HGETALL "xts:positions:open" 2>/dev/null)
    if [ -n "$positions" ]; then
        echo "$positions" | sed 's/^/  /'
    else
        echo "  No open positions"
    fi
    echo ""

    echo -e "${YELLOW}Position Summary:${NC}"
    redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" HGETALL "xts:positions:summary" 2>/dev/null | sed 's/^/  /' || echo "  No summary available"
    echo ""

    if [ "$VERBOSE" = true ]; then
        echo -e "${YELLOW}P&L Today:${NC}"
        redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" GET "xts:pnl:today" 2>/dev/null | sed 's/^/  /' || echo "  0.00"
        echo ""
    fi
}

# Monitor Margin
monitor_margin() {
    print_header "MARGIN STATUS"

    echo -e "${YELLOW}Margin Utilization:${NC}"
    redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" HGETALL "xts:margin" 2>/dev/null | sed 's/^/  /' || echo "  No margin data"
    echo ""

    echo -e "${YELLOW}Margin Limits:${NC}"
    redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" HGETALL "xts:margin:limits" 2>/dev/null | sed 's/^/  /' || echo "  No limit data"
    echo ""
}

# Monitor Risk
monitor_risk() {
    print_header "RISK STATUS"

    echo -e "${YELLOW}Risk Metrics:${NC}"
    redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" HGETALL "xts:risk:metrics" 2>/dev/null | sed 's/^/  /' || echo "  No risk data"
    echo ""

    echo -e "${YELLOW}Risk Limits:${NC}"
    redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" HGETALL "xts:risk:limits" 2>/dev/null | sed 's/^/  /' || echo "  No limit data"
    echo ""

    echo -e "${YELLOW}Kill Switch Status:${NC}"
    local kill_switch=$(redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" GET "xts:kill_switch" 2>/dev/null)
    if [ "$kill_switch" = "1" ] || [ "$kill_switch" = "true" ]; then
        echo -e "  ${RED}KILL SWITCH ACTIVE${NC}"
    else
        echo -e "  ${GREEN}Normal (not active)${NC}"
    fi
    echo ""
}

# Monitor Latency
monitor_latency() {
    print_header "LATENCY METRICS"

    echo -e "${YELLOW}Process Latencies:${NC}"
    redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" HGETALL "xts:latency:process" 2>/dev/null | sed 's/^/  /' || echo "  No latency data"
    echo ""

    echo -e "${YELLOW}Order Latencies:${NC}"
    redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" HGETALL "xts:latency:order" 2>/dev/null | sed 's/^/  /' || echo "  No order latency data"
    echo ""

    # Redis latency
    echo -e "${YELLOW}Redis Latency:${NC}"
    local start=$(date +%s%N)
    redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" PING > /dev/null 2>&1
    local end=$(date +%s%N)
    local latency=$(( (end - start) / 1000000 ))
    echo "  Redis PING: ${latency}ms"
    echo ""
}

# Monitor Streams
monitor_streams() {
    print_header "REDIS STREAMS"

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

    printf "%-35s %-10s %-15s\n" "STREAM" "LENGTH" "GROUPS"
    echo "-------------------------------------------------------------"

    for stream in "${streams[@]}"; do
        local len=$(redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" XLEN "$stream" 2>/dev/null || echo "0")
        local groups=$(redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" XINFO GROUPS "$stream" 2>/dev/null | grep -c "name" || echo "0")
        printf "%-35s %-10s %-15s\n" "$stream" "$len" "$groups"
    done
    echo ""

    if [ "$VERBOSE" = true ]; then
        echo -e "${YELLOW}Stream Details:${NC}"
        for stream in "${streams[@]}"; do
            echo -e "  ${MAGENTA}$stream:${NC}"
            redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" XINFO STREAM "$stream" 2>/dev/null | head -10 | sed 's/^/    /' || echo "    Stream not found"
        done
        echo ""
    fi
}

# Monitor All (Dashboard)
monitor_all() {
    clear
    print_header "XTS HFT SYSTEM DASHBOARD"

    # Process status (compact)
    echo -e "${YELLOW}PROCESSES:${NC}"
    local processes=("market_data" "strategy" "oms" "rms" "execution" "position")
    for proc in "${processes[@]}"; do
        local pid=$(pgrep -f "python.*${proc}_process" 2>/dev/null | head -1)
        if [ -n "$pid" ]; then
            echo -ne "  ${GREEN}$proc${NC} "
        else
            echo -ne "  ${RED}$proc${NC} "
        fi
    done
    echo ""
    echo ""

    # Redis status (compact)
    echo -e "${YELLOW}REDIS:${NC}"
    if redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" ping > /dev/null 2>&1; then
        local mem=$(redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" INFO memory 2>/dev/null | grep "used_memory_human" | cut -d: -f2 | tr -d '\r')
        local ticks=$(redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" XLEN "xts:ticks" 2>/dev/null || echo "0")
        local signals=$(redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" XLEN "xts:signals" 2>/dev/null || echo "0")
        echo -e "  Status: ${GREEN}Running${NC} | Memory: $mem | Ticks: $ticks | Signals: $signals"
    else
        echo -e "  Status: ${RED}Not Running${NC}"
    fi
    echo ""

    # Kill switch
    echo -e "${YELLOW}KILL SWITCH:${NC}"
    local kill_switch=$(redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" GET "xts:kill_switch" 2>/dev/null)
    if [ "$kill_switch" = "1" ] || [ "$kill_switch" = "true" ]; then
        echo -e "  ${RED}ACTIVE - TRADING HALTED${NC}"
    else
        echo -e "  ${GREEN}Normal${NC}"
    fi
    echo ""

    # Positions (compact)
    echo -e "${YELLOW}POSITIONS:${NC}"
    local pos_count=$(redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" HLEN "xts:positions:open" 2>/dev/null || echo "0")
    local pnl=$(redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" GET "xts:pnl:today" 2>/dev/null || echo "0")
    echo "  Open: $pos_count | Today P&L: $pnl"
    echo ""

    echo -e "${CYAN}================================================================${NC}"
    echo "Press Ctrl+C to exit"
}

# Run monitoring with watch
run_monitor() {
    case $COMPONENT in
        all)        monitor_all ;;
        processes)  monitor_processes ;;
        redis)      monitor_redis ;;
        timescaledb) monitor_timescaledb ;;
        orders)     monitor_orders ;;
        positions)  monitor_positions ;;
        margin)     monitor_margin ;;
        risk)       monitor_risk ;;
        latency)    monitor_latency ;;
        streams)    monitor_streams ;;
        *)
            echo -e "${RED}Unknown component: $COMPONENT${NC}"
            show_help
            exit 1
            ;;
    esac
}

# Main
main() {
    parse_args "$@"

    if [ "$WATCH_INTERVAL" -gt 0 ]; then
        while true; do
            clear
            run_monitor
            sleep "$WATCH_INTERVAL"
        done
    else
        run_monitor
    fi
}

main "$@"
