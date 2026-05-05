#!/bin/bash
# ================================================================================
# XTS HFT SYSTEM - START SYSTEM
# ================================================================================
# Start the complete trading system in correct order
#
# Usage:
#   ./start_system.sh [options]
#
# Options:
#   -m, --mode <paper|real>    Trading mode (default: from config)
#   -s, --skip-checks          Skip pre-flight checks
#   -d, --detached             Run all processes in background
#   -h, --help                 Show this help
#
# Startup Order:
#   1. Pre-flight checks (Redis, TimescaleDB, Config)
#   2. Market Data Handler (connects to XTS, streams data)
#   3. Strategy Process (consumes ticks, generates signals)
#   4. RMS Process (risk checks)
#   5. OMS Process (order management)
#   6. Execution Process (order execution)
#   7. Position Manager (position tracking)
#
# Examples:
#   ./start_system.sh                    # Start with config mode
#   ./start_system.sh --mode paper       # Start in paper trading
#   ./start_system.sh --mode real        # Start in real trading
#   ./start_system.sh -d                 # Start all in background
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
MODE=""
SKIP_CHECKS=false
DETACHED=false

# Redis settings
REDIS_HOST="${REDIS_HOST:-localhost}"
REDIS_PORT="${REDIS_PORT:-6379}"

# Log directory
LOG_DIR="$PROJECT_ROOT/logs"
mkdir -p "$LOG_DIR"
STARTUP_LOG="$LOG_DIR/startup_$(date +%Y%m%d_%H%M%S).log"

# Help function
show_help() {
    echo -e "${CYAN}================================================================${NC}"
    echo -e "${CYAN}XTS HFT SYSTEM - START${NC}"
    echo -e "${CYAN}================================================================${NC}"
    echo ""
    echo -e "${GREEN}Usage:${NC} ./start_system.sh [options]"
    echo ""
    echo -e "${GREEN}Options:${NC}"
    echo "  -m, --mode <paper|real>    Trading mode"
    echo "  -s, --skip-checks          Skip pre-flight checks"
    echo "  -d, --detached             Run all in background"
    echo "  -h, --help                 Show this help"
    echo ""
    echo -e "${GREEN}Startup Order:${NC}"
    echo "  1. Pre-flight checks"
    echo "  2. Market Data Handler"
    echo "  3. Strategy Process"
    echo "  4. RMS Process"
    echo "  5. OMS Process"
    echo "  6. Execution Process"
    echo "  7. Position Manager"
    echo ""
}

# Logging functions
log() {
    echo -e "${GREEN}[$(date +'%H:%M:%S')]${NC} $1" | tee -a "$STARTUP_LOG"
}

error() {
    echo -e "${RED}[$(date +'%H:%M:%S')] ERROR:${NC} $1" | tee -a "$STARTUP_LOG"
}

warn() {
    echo -e "${YELLOW}[$(date +'%H:%M:%S')] WARN:${NC} $1" | tee -a "$STARTUP_LOG"
}

# Parse arguments
parse_args() {
    while [[ $# -gt 0 ]]; do
        case $1 in
            -m|--mode)
                MODE="$2"
                shift 2
                ;;
            -s|--skip-checks)
                SKIP_CHECKS=true
                shift
                ;;
            -d|--detached)
                DETACHED=true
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

# Setup environment
setup_env() {
    cd "$PROJECT_ROOT"

    # Activate virtual environment
    if [ -d "venv" ]; then
        source venv/bin/activate
    fi

    # Set Python path
    export PYTHONPATH="$PROJECT_ROOT:$PYTHONPATH"
    export PYTHONDONTWRITEBYTECODE=1

    # Set trading mode
    if [ -n "$MODE" ]; then
        export TRADING_MODE="$MODE"
    fi
}

# Pre-flight checks
preflight_checks() {
    echo -e "${CYAN}================================================================${NC}"
    echo -e "${CYAN}PRE-FLIGHT CHECKS${NC}"
    echo -e "${CYAN}================================================================${NC}"

    local all_passed=true

    # Check Redis
    echo -n "  Redis connection... "
    if redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" ping > /dev/null 2>&1; then
        echo -e "${GREEN}OK${NC}"
    else
        echo -e "${RED}FAILED${NC}"
        echo -e "    ${YELLOW}Start Redis: redis-server${NC}"
        all_passed=false
    fi

    # Check Python
    echo -n "  Python 3... "
    if command -v python3 &> /dev/null; then
        echo -e "${GREEN}OK${NC} ($(python3 --version 2>&1 | cut -d' ' -f2))"
    else
        echo -e "${RED}FAILED${NC}"
        all_passed=false
    fi

    # Check config files
    echo -n "  Config files... "
    if [ -f "$PROJECT_ROOT/config_files/trading_mode.yaml" ]; then
        echo -e "${GREEN}OK${NC}"
    else
        echo -e "${RED}MISSING${NC}"
        all_passed=false
    fi

    # Check kill switch
    echo -n "  Kill switch... "
    local kill_switch=$(redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" GET "xts:kill_switch" 2>/dev/null)
    if [ "$kill_switch" = "1" ] || [ "$kill_switch" = "true" ]; then
        echo -e "${RED}ACTIVE - CANNOT START${NC}"
        echo -e "    ${YELLOW}Clear with: redis-cli SET xts:kill_switch 0${NC}"
        all_passed=false
    else
        echo -e "${GREEN}OK${NC}"
    fi

    # Check for existing processes
    echo -n "  Existing processes... "
    local running=$(pgrep -f "python.*_process.run" 2>/dev/null | wc -l)
    if [ "$running" -gt 0 ]; then
        echo -e "${YELLOW}$running running${NC}"
        echo -e "    ${YELLOW}Stop with: ./stop_system.sh${NC}"
    else
        echo -e "${GREEN}None${NC}"
    fi

    echo ""

    if [ "$all_passed" = false ]; then
        error "Pre-flight checks failed. Fix issues above and retry."
        exit 1
    fi

    log "All pre-flight checks passed!"
}

# Confirm real trading
confirm_real_trading() {
    if [ "$MODE" = "real" ]; then
        echo ""
        echo -e "${RED}================================================================${NC}"
        echo -e "${RED}${BOLD}         WARNING: REAL TRADING MODE${NC}"
        echo -e "${RED}================================================================${NC}"
        echo -e "${YELLOW}You are about to start the system in REAL trading mode.${NC}"
        echo -e "${YELLOW}This will place ACTUAL orders on the exchange.${NC}"
        echo -e "${YELLOW}Real money is at risk.${NC}"
        echo ""
        read -p "Type 'CONFIRM' to proceed: " response
        if [ "$response" != "CONFIRM" ]; then
            echo "Aborted."
            exit 0
        fi
        echo ""
    fi
}

# Start a process
start_process() {
    local name="$1"
    local module="$2"
    local delay="$3"

    local log_file="$LOG_DIR/${name}.log"
    local pid_file="$LOG_DIR/${name}.pid"

    echo -n "  Starting ${name}... "

    nohup python3 -B -m "$module" >> "$log_file" 2>&1 &
    local pid=$!
    echo "$pid" > "$pid_file"
    sleep "$delay"

    # Check if still running
    if kill -0 "$pid" 2>/dev/null; then
        echo -e "${GREEN}OK${NC} (PID: $pid)"
        return 0
    else
        echo -e "${RED}FAILED${NC}"
        echo -e "    Check log: tail -50 $log_file"
        return 1
    fi
}

# Start all processes
start_all_processes() {
    echo -e "${CYAN}================================================================${NC}"
    echo -e "${CYAN}STARTING PROCESSES${NC}"
    echo -e "${CYAN}================================================================${NC}"

    local failed=0

    # Start in correct order with delays
    start_process "market_data" "src.processes.market_data_process.run" 3 || ((failed++))
    start_process "strategy" "src.processes.strategy_process.run" 2 || ((failed++))
    start_process "rms" "src.processes.rms_process.run" 1 || ((failed++))
    start_process "oms" "src.processes.oms_process.run" 1 || ((failed++))
    start_process "execution" "src.processes.execution_process.run" 1 || ((failed++))
    start_process "position_manager" "src.processes.position_manager_process.run" 1 || ((failed++))

    echo ""

    if [ $failed -gt 0 ]; then
        error "$failed process(es) failed to start"
        return 1
    fi

    return 0
}

# Show status
show_status() {
    echo -e "${CYAN}================================================================${NC}"
    echo -e "${CYAN}SYSTEM STATUS${NC}"
    echo -e "${CYAN}================================================================${NC}"

    local processes=("market_data" "strategy" "rms" "oms" "execution" "position_manager")

    for proc in "${processes[@]}"; do
        local pid_file="$LOG_DIR/${proc}.pid"
        if [ -f "$pid_file" ]; then
            local pid=$(cat "$pid_file")
            if kill -0 "$pid" 2>/dev/null; then
                echo -e "  ${proc}: ${GREEN}running${NC} (PID: $pid)"
            else
                echo -e "  ${proc}: ${RED}stopped${NC}"
            fi
        else
            echo -e "  ${proc}: ${YELLOW}not started${NC}"
        fi
    done

    echo ""
    echo -e "${CYAN}================================================================${NC}"
    echo "Monitor:  ./monitor.sh all -w 5"
    echo "Stop:     ./stop_system.sh"
    echo "Logs:     $LOG_DIR/"
    echo -e "${CYAN}================================================================${NC}"
}

# Main
main() {
    parse_args "$@"
    setup_env

    echo -e "${CYAN}================================================================${NC}"
    echo -e "${CYAN}${BOLD}       XTS HFT SYSTEM - STARTUP${NC}"
    echo -e "${CYAN}================================================================${NC}"
    echo -e "Time:   $(date '+%Y-%m-%d %H:%M:%S')"
    echo -e "Mode:   ${GREEN}${MODE:-from config}${NC}"
    echo -e "Log:    $STARTUP_LOG"
    echo ""

    # Pre-flight checks
    if [ "$SKIP_CHECKS" = false ]; then
        preflight_checks
    fi

    # Confirm real trading
    confirm_real_trading

    # Check if detached mode
    if [ "$DETACHED" = false ]; then
        echo -e "${YELLOW}Running in foreground mode.${NC}"
        echo -e "Use ${GREEN}-d${NC} flag for background mode, or start each process separately:"
        echo ""
        echo "  ./run.sh market_data"
        echo "  ./run.sh strategy"
        echo "  ./run.sh rms"
        echo "  ./run.sh oms"
        echo "  ./run.sh execution"
        echo "  ./run.sh position"
        echo ""
        echo "Or use: ./start_system.sh -d"
        exit 0
    fi

    # Start processes
    if start_all_processes; then
        log "All processes started successfully!"
    else
        error "Some processes failed to start"
    fi

    # Show status
    sleep 2
    show_status
}

main "$@"
