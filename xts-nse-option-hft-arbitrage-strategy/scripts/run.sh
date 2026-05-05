#!/bin/bash
# ================================================================================
# XTS HFT SYSTEM - UNIFIED PROCESS RUNNER
# ================================================================================
# Run individual processes with flags
#
# Usage:
#   ./run.sh <process> [options]
#
# Processes:
#   market_data    - Market Data Handler (XTS WebSocket -> Redis)
#   strategy       - Trading Strategy (Signal Generation)
#   oms            - Order Management System
#   rms            - Risk Management System
#   execution      - Order Execution Engine
#   position       - Position Manager
#   all            - Run all processes (use start_system.sh instead)
#
# Options:
#   -m, --mode     Trading mode: paper|real (default: from config)
#   -l, --log      Log level: debug|info|warning|error (default: info)
#   -b, --background  Run in background
#   -h, --help     Show this help
#
# Examples:
#   ./run.sh strategy                    # Run strategy process
#   ./run.sh oms --mode paper            # Run OMS in paper mode
#   ./run.sh execution -l debug          # Run execution with debug logging
#   ./run.sh market_data -b              # Run market data in background
# ================================================================================

set -e

# Script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# Default values
PROCESS=""
MODE=""
LOG_LEVEL="info"
BACKGROUND=false

# Process mapping
declare -A PROCESS_MAP=(
    ["market_data"]="src.processes.market_data_process.run"
    ["strategy"]="src.processes.strategy_process.run"
    ["oms"]="src.processes.oms_process.run"
    ["rms"]="src.processes.rms_process.run"
    ["execution"]="src.processes.execution_process.run"
    ["position"]="src.processes.position_manager_process.run"
)

# Help function
show_help() {
    echo -e "${CYAN}================================================================${NC}"
    echo -e "${CYAN}XTS HFT SYSTEM - PROCESS RUNNER${NC}"
    echo -e "${CYAN}================================================================${NC}"
    echo ""
    echo -e "${GREEN}Usage:${NC} ./run.sh <process> [options]"
    echo ""
    echo -e "${GREEN}Available Processes:${NC}"
    echo "  market_data    Market Data Handler (XTS WebSocket -> Redis)"
    echo "  strategy       Trading Strategy (Signal Generation)"
    echo "  oms            Order Management System"
    echo "  rms            Risk Management System"
    echo "  execution      Order Execution Engine"
    echo "  position       Position Manager"
    echo ""
    echo -e "${GREEN}Options:${NC}"
    echo "  -m, --mode <paper|real>    Trading mode (default: from config)"
    echo "  -l, --log <level>          Log level: debug|info|warning|error"
    echo "  -b, --background           Run process in background"
    echo "  -h, --help                 Show this help message"
    echo ""
    echo -e "${GREEN}Examples:${NC}"
    echo "  ./run.sh strategy                    # Run strategy"
    echo "  ./run.sh oms --mode paper            # Run OMS in paper mode"
    echo "  ./run.sh execution -l debug          # Debug logging"
    echo "  ./run.sh market_data -b              # Run in background"
    echo ""
}

# Parse arguments
parse_args() {
    if [ $# -eq 0 ]; then
        show_help
        exit 0
    fi

    PROCESS="$1"
    shift

    while [[ $# -gt 0 ]]; do
        case $1 in
            -m|--mode)
                MODE="$2"
                shift 2
                ;;
            -l|--log)
                LOG_LEVEL="$2"
                shift 2
                ;;
            -b|--background)
                BACKGROUND=true
                shift
                ;;
            -h|--help)
                show_help
                exit 0
                ;;
            *)
                echo -e "${RED}Unknown option: $1${NC}"
                show_help
                exit 1
                ;;
        esac
    done
}

# Validate process
validate_process() {
    if [ -z "${PROCESS_MAP[$PROCESS]}" ]; then
        echo -e "${RED}Error: Unknown process '$PROCESS'${NC}"
        echo ""
        echo "Available processes: ${!PROCESS_MAP[@]}"
        exit 1
    fi
}

# Setup environment
setup_env() {
    cd "$PROJECT_ROOT"

    # Activate virtual environment if exists
    if [ -d "venv" ]; then
        source venv/bin/activate
    fi

    # Set Python path
    export PYTHONPATH="$PROJECT_ROOT:$PYTHONPATH"
    export PYTHONDONTWRITEBYTECODE=1

    # Set trading mode if specified
    if [ -n "$MODE" ]; then
        export TRADING_MODE="$MODE"
    fi

    # Set log level
    export LOG_LEVEL="$LOG_LEVEL"

    # Create logs directory
    mkdir -p "$PROJECT_ROOT/logs"
}

# Run process
run_process() {
    local module="${PROCESS_MAP[$PROCESS]}"
    local log_file="$PROJECT_ROOT/logs/${PROCESS}.log"

    echo -e "${CYAN}================================================================${NC}"
    echo -e "${CYAN}Starting: ${PROCESS^^}${NC}"
    echo -e "${CYAN}================================================================${NC}"
    echo -e "Module:     ${GREEN}$module${NC}"
    echo -e "Mode:       ${GREEN}${MODE:-from config}${NC}"
    echo -e "Log Level:  ${GREEN}$LOG_LEVEL${NC}"
    echo -e "Background: ${GREEN}$BACKGROUND${NC}"
    echo -e "Log File:   ${GREEN}$log_file${NC}"
    echo -e "${CYAN}================================================================${NC}"
    echo ""

    if [ "$BACKGROUND" = true ]; then
        echo -e "${YELLOW}Running in background...${NC}"
        nohup python3 -B -m "$module" >> "$log_file" 2>&1 &
        local pid=$!
        echo -e "${GREEN}Process started with PID: $pid${NC}"
        echo "$pid" > "$PROJECT_ROOT/logs/${PROCESS}.pid"
        echo -e "Logs: tail -f $log_file"
    else
        echo -e "${YELLOW}Running in foreground (Ctrl+C to stop)...${NC}"
        echo ""
        python3 -B -m "$module" 2>&1 | tee -a "$log_file"
    fi
}

# Main
main() {
    parse_args "$@"
    validate_process
    setup_env
    run_process
}

main "$@"
