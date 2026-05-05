#!/bin/bash
# ================================================================================
# XTS HFT SYSTEM - STOP SYSTEM
# ================================================================================
# Stop all trading system processes gracefully
#
# Usage:
#   ./stop_system.sh [options]
#
# Options:
#   -f, --force        Force kill (SIGKILL) instead of graceful shutdown
#   -p, --process      Stop specific process only
#   -r, --stop-redis   Also stop Redis server
#   -c, --cancel       Cancel all pending orders before stopping (real mode)
#   -h, --help         Show this help
#
# Shutdown Order (reverse of startup):
#   1. Execution Process (stop placing new orders)
#   2. OMS Process (order management)
#   3. RMS Process (risk checks)
#   4. Strategy Process (signal generation)
#   5. Position Manager (position tracking)
#   6. Market Data Handler (last to ensure data flow until end)
#
# Examples:
#   ./stop_system.sh                    # Graceful shutdown all
#   ./stop_system.sh --force            # Force kill all processes
#   ./stop_system.sh -p strategy        # Stop only strategy process
#   ./stop_system.sh -c                 # Cancel orders then stop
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
NC='\033[0m'
BOLD='\033[1m'

# Default values
FORCE=false
SPECIFIC_PROCESS=""
STOP_REDIS=false
CANCEL_ORDERS=false

# Redis settings
REDIS_HOST="${REDIS_HOST:-localhost}"
REDIS_PORT="${REDIS_PORT:-6379}"

# Log directory
LOG_DIR="$PROJECT_ROOT/logs"

# Help function
show_help() {
    echo -e "${CYAN}================================================================${NC}"
    echo -e "${CYAN}XTS HFT SYSTEM - STOP${NC}"
    echo -e "${CYAN}================================================================${NC}"
    echo ""
    echo -e "${GREEN}Usage:${NC} ./stop_system.sh [options]"
    echo ""
    echo -e "${GREEN}Options:${NC}"
    echo "  -f, --force        Force kill (SIGKILL)"
    echo "  -p, --process      Stop specific process only"
    echo "  -r, --stop-redis   Also stop Redis server"
    echo "  -c, --cancel       Cancel pending orders first"
    echo "  -h, --help         Show this help"
    echo ""
    echo -e "${GREEN}Available Processes:${NC}"
    echo "  market_data, strategy, rms, oms, execution, position_manager"
    echo ""
    echo -e "${GREEN}Examples:${NC}"
    echo "  ./stop_system.sh                # Graceful shutdown"
    echo "  ./stop_system.sh --force        # Force kill all"
    echo "  ./stop_system.sh -p strategy    # Stop only strategy"
    echo ""
}

# Logging functions
log() {
    echo -e "${GREEN}[$(date +'%H:%M:%S')]${NC} $1"
}

error() {
    echo -e "${RED}[$(date +'%H:%M:%S')] ERROR:${NC} $1"
}

warn() {
    echo -e "${YELLOW}[$(date +'%H:%M:%S')] WARN:${NC} $1"
}

info() {
    echo -e "${BLUE}[$(date +'%H:%M:%S')]${NC} $1"
}

# Parse arguments
parse_args() {
    while [[ $# -gt 0 ]]; do
        case $1 in
            -f|--force)
                FORCE=true
                shift
                ;;
            -p|--process)
                SPECIFIC_PROCESS="$2"
                shift 2
                ;;
            -r|--stop-redis)
                STOP_REDIS=true
                shift
                ;;
            -c|--cancel)
                CANCEL_ORDERS=true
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

# Activate kill switch
activate_kill_switch() {
    if redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" ping > /dev/null 2>&1; then
        redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" SET "xts:kill_switch" "1" > /dev/null
        log "Kill switch activated"
    fi
}

# Cancel all pending orders
cancel_pending_orders() {
    if [ "$CANCEL_ORDERS" = true ]; then
        echo -e "${YELLOW}Cancelling all pending orders...${NC}"

        if redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" ping > /dev/null 2>&1; then
            # Get count of active orders
            local active_orders=$(redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" HLEN "xts:orders:active" 2>/dev/null || echo "0")

            if [ "$active_orders" != "0" ] && [ -n "$active_orders" ]; then
                warn "Found $active_orders active orders"

                # Publish cancel all signal
                redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" PUBLISH "xts:commands" "CANCEL_ALL" > /dev/null

                # Wait for cancellations
                sleep 3

                local remaining=$(redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" HLEN "xts:orders:active" 2>/dev/null || echo "0")
                if [ "$remaining" = "0" ]; then
                    log "All orders cancelled"
                else
                    warn "$remaining orders still pending"
                fi
            else
                log "No active orders to cancel"
            fi
        fi
    fi
}

# Stop a single process
stop_process() {
    local name="$1"
    local process_pattern="$2"
    local pid_file="$LOG_DIR/${name}.pid"
    local timeout=10

    echo -n "  Stopping ${name}... "

    # Try PID file first
    if [ -f "$pid_file" ]; then
        local pid=$(cat "$pid_file")

        if kill -0 "$pid" 2>/dev/null; then
            if [ "$FORCE" = true ]; then
                kill -9 "$pid" 2>/dev/null || true
                echo -e "${GREEN}killed${NC} (PID: $pid)"
            else
                # Graceful shutdown with SIGTERM
                kill -TERM "$pid" 2>/dev/null || true

                # Wait for process to exit
                local waited=0
                while [ $waited -lt $timeout ]; do
                    if ! kill -0 "$pid" 2>/dev/null; then
                        echo -e "${GREEN}stopped${NC} (PID: $pid)"
                        rm -f "$pid_file"
                        return 0
                    fi
                    sleep 1
                    waited=$((waited + 1))
                done

                # Force kill if still running
                kill -9 "$pid" 2>/dev/null || true
                echo -e "${YELLOW}force killed${NC} (PID: $pid)"
            fi
            rm -f "$pid_file"
            return 0
        else
            rm -f "$pid_file"
        fi
    fi

    # Try to find by process pattern
    local pids=$(pgrep -f "$process_pattern" 2>/dev/null || true)

    if [ -n "$pids" ]; then
        for pid in $pids; do
            if [ "$FORCE" = true ]; then
                kill -9 "$pid" 2>/dev/null || true
            else
                kill -TERM "$pid" 2>/dev/null || true
            fi
        done
        sleep 1

        # Force kill remaining
        pids=$(pgrep -f "$process_pattern" 2>/dev/null || true)
        if [ -n "$pids" ]; then
            for pid in $pids; do
                kill -9 "$pid" 2>/dev/null || true
            done
        fi
        echo -e "${GREEN}stopped${NC}"
    else
        echo -e "${BLUE}not running${NC}"
    fi
}

# Stop all processes in order
stop_all_processes() {
    echo -e "${CYAN}================================================================${NC}"
    echo -e "${CYAN}STOPPING PROCESSES${NC}"
    echo -e "${CYAN}================================================================${NC}"

    # Stop in reverse order of startup
    stop_process "execution" "python.*execution_process"
    stop_process "oms" "python.*oms_process"
    stop_process "rms" "python.*rms_process"
    stop_process "strategy" "python.*strategy_process"
    stop_process "position_manager" "python.*position_manager_process"
    stop_process "market_data" "python.*market_data_process"

    echo ""
}

# Stop specific process
stop_specific_process() {
    local name="$SPECIFIC_PROCESS"

    echo -e "${CYAN}================================================================${NC}"
    echo -e "${CYAN}STOPPING: ${name^^}${NC}"
    echo -e "${CYAN}================================================================${NC}"

    case $name in
        market_data)
            stop_process "market_data" "python.*market_data_process"
            ;;
        strategy)
            stop_process "strategy" "python.*strategy_process"
            ;;
        rms)
            stop_process "rms" "python.*rms_process"
            ;;
        oms)
            stop_process "oms" "python.*oms_process"
            ;;
        execution)
            stop_process "execution" "python.*execution_process"
            ;;
        position_manager|position)
            stop_process "position_manager" "python.*position_manager_process"
            ;;
        *)
            error "Unknown process: $name"
            exit 1
            ;;
    esac

    echo ""
}

# Stop Redis
stop_redis() {
    if [ "$STOP_REDIS" = true ]; then
        echo -e "${CYAN}================================================================${NC}"
        echo -e "${CYAN}STOPPING REDIS${NC}"
        echo -e "${CYAN}================================================================${NC}"

        if redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" ping > /dev/null 2>&1; then
            echo -n "  Stopping Redis... "
            redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" SHUTDOWN SAVE 2>/dev/null || true
            echo -e "${GREEN}stopped${NC}"
        else
            echo -e "  Redis: ${BLUE}not running${NC}"
        fi
        echo ""
    fi
}

# Show final status
show_final_status() {
    echo -e "${CYAN}================================================================${NC}"
    echo -e "${CYAN}FINAL STATUS${NC}"
    echo -e "${CYAN}================================================================${NC}"

    local all_stopped=true
    local processes=("market_data_process" "strategy_process" "rms_process" "oms_process" "execution_process" "position_manager_process")

    for proc in "${processes[@]}"; do
        if pgrep -f "python.*${proc}" > /dev/null 2>&1; then
            echo -e "  ${proc}: ${RED}still running${NC}"
            all_stopped=false
        else
            echo -e "  ${proc}: ${GREEN}stopped${NC}"
        fi
    done

    echo ""

    if [ "$all_stopped" = true ]; then
        echo -e "${GREEN}================================================================${NC}"
        echo -e "${GREEN}ALL PROCESSES STOPPED SUCCESSFULLY${NC}"
        echo -e "${GREEN}================================================================${NC}"
    else
        echo -e "${YELLOW}================================================================${NC}"
        echo -e "${YELLOW}SOME PROCESSES STILL RUNNING${NC}"
        echo -e "${YELLOW}Use --force to kill remaining processes${NC}"
        echo -e "${YELLOW}================================================================${NC}"
    fi

    echo ""
    echo "To restart: ./start_system.sh -d"
    echo "Logs: $LOG_DIR/"
}

# Main
main() {
    parse_args "$@"

    echo -e "${CYAN}================================================================${NC}"
    echo -e "${CYAN}${BOLD}       XTS HFT SYSTEM - SHUTDOWN${NC}"
    echo -e "${CYAN}================================================================${NC}"
    echo -e "Time:  $(date '+%Y-%m-%d %H:%M:%S')"
    echo -e "Mode:  ${FORCE:+${RED}FORCE${NC}}${FORCE:-${GREEN}Graceful${NC}}"
    echo ""

    # Activate kill switch first
    activate_kill_switch

    # Cancel orders if requested
    cancel_pending_orders

    # Stop processes
    if [ -n "$SPECIFIC_PROCESS" ]; then
        stop_specific_process
    else
        stop_all_processes
    fi

    # Stop Redis if requested
    stop_redis

    # Clean up PID files
    rm -f "$LOG_DIR"/*.pid 2>/dev/null || true

    # Show final status
    show_final_status
}

main "$@"
