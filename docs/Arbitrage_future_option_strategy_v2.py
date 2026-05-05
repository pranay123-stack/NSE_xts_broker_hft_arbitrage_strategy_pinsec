#-----------------------version 2[exit mecahnism] -------------------------
"""
================================================================================
INTELLIGENT ARBITRAGE TRADING SYSTEM v2.1
================================================================================
This system implements an automated arbitrage strategy between NIFTY futures 
and synthetic futures (created using ATM call and put options).

Key Features:
- Automatic detection of arbitrage opportunities (ARB1 and ARB2)
- Position monitoring with P&L tracking
- Intelligent exit conditions based on spread convergence
- Paper trading with realistic fill simulation
- Comprehensive logging and session management
- Millisecond latency tracking for execution
- 5-point minimum spread requirement
- Direction-based exit logic (positive/negative spread)

Author: Trading System
Version: 2.1 - Enhanced with latency tracking and improved exit logic
================================================================================

spread point-15 point minimum , no new position when we have a open psoition
"""

# ================================================================================
# SECTION 1: IMPORTS AND DEPENDENCIES
# ================================================================================
"""
This section imports all required libraries for the trading system including:
- datetime/time: For time-based operations and scheduling
- json: For data persistence
- logging: For comprehensive system logging
- threading: For concurrent operations
- signal handling: For graceful shutdowns
"""

from datetime import datetime, timedelta
import json
import logging
from logging.handlers import RotatingFileHandler
import colorlog
from Connect import XTSConnect
from MarketDataSocketClient import MDSocket_io
import os
import shutil
import signal
import sys
import atexit
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import random
import time
from collections import deque


# ================================================================================
# SECTION 2: ENHANCED LOGGING SYSTEM
# ================================================================================
"""
Custom logging wrapper that provides:
- Rate limiting to reduce log spam
- Once-only logging for unique events
- Market snapshot intervals
- Position update intervals
- Trader-friendly message formatting
"""

class TradingLogger:
    """Enhanced logger with trader-focused output and reduced spam"""
    
    def __init__(self, logger):
        self.logger = logger
        self.last_logged_states = {}
        self.message_counts = {}
        self.last_position_update = time.time()
        self.position_update_interval = 30  # seconds
        self.market_snapshot_interval = 60  # seconds
        self.last_market_snapshot = time.time()
        self.last_spread_alert = 0
        self.spread_alert_threshold = 0.5  # points
        
    def log_once(self, key, message, level='info'):
        """Log a message only once per key"""
        if key not in self.last_logged_states:
            self.last_logged_states[key] = message
            getattr(self.logger, level)(message)
            return True
        return False
    
    def log_rate_limited(self, key, message, interval=10, level='info'):
        """Log messages with rate limiting"""
        current_time = time.time()
        if key not in self.message_counts:
            self.message_counts[key] = {'last_time': 0, 'count': 0}
        
        if current_time - self.message_counts[key]['last_time'] >= interval:
            count = self.message_counts[key]['count']
            if count > 0:
                message = f"{message} (suppressed {count} similar messages)"
            getattr(self.logger, level)(message)
            self.message_counts[key] = {'last_time': current_time, 'count': 0}
        else:
            self.message_counts[key]['count'] += 1


# ================================================================================
# SECTION 2A: EXECUTION LATENCY TRACKER
# ================================================================================
"""
Tracks execution latency in milliseconds for performance monitoring
"""

class ExecutionLatencyTracker:
    """Track execution latency in milliseconds"""
    
    def __init__(self):
        self.latencies = {}
        self.start_times = {}
    
    def start_timer(self, key):
        """Start timing for a specific operation"""
        self.start_times[key] = time.perf_counter()
    
    def end_timer(self, key):
        """End timing and calculate latency in milliseconds"""
        if key in self.start_times:
            latency_ms = (time.perf_counter() - self.start_times[key]) * 1000
            self.latencies[key] = latency_ms
            return latency_ms
        return 0
    
    def get_summary(self):
        """Get summary of all latencies"""
        return {k: f"{v:.2f}ms" for k, v in self.latencies.items()}


# ================================================================================
# SECTION 3: ARBITRAGE DECISION ENGINE
# ================================================================================
"""
Intelligent decision-making system that:
- Analyzes market conditions for arbitrage opportunities
- Determines which strategy (ARB1 or ARB2) to execute
- Calculates expected P&L
- Tracks spread history and trends
- Provides execution recommendations with urgency levels
"""

class ArbitrageDecisionEngine:
    """Intelligent system to decide which arbitrage strategy to execute and when"""
    
    def __init__(self, min_spread_threshold=5.0, max_spread_threshold=15.0):
        self.min_spread_threshold = min_spread_threshold
        self.max_spread_threshold = max_spread_threshold
        self.last_analysis_time = 0
        self.analysis_interval = 5  # Analyze every 5 seconds
        self.spread_history = deque(maxlen=20)
        self.decision_history = []
        
    def analyze_arbitrage_opportunity(self, latest_data, call_id, put_id):
        """Analyze current market conditions for arbitrage opportunities"""
        
        # Get current prices
        call_ltp = latest_data["nifty_call_sept2025"].get("LastTradedPrice", 0)
        put_ltp = latest_data["nifty_put_sept2025"].get("LastTradedPrice", 0)
        futures_ltp = latest_data["nifty_futures_sept2025"].get("LastTradedPrice", 0)
        spot_ltp = latest_data["nifty_spot"].get("LastTradedPrice", 0)
        
        # Validate data
        if call_ltp <= 0 or put_ltp <= 0 or futures_ltp <= 0:
            return {
                "executable": False,
                "reason": "Incomplete price data",
                "strategy": None
            }
        
        if call_id is None or put_id is None:
            return {
                "executable": False,
                "reason": "Option instruments not yet extracted",
                "strategy": None
            }
        
        # Calculate key metrics
        strike = round_to_nearest_50(futures_ltp)
        synthetic_value = call_ltp - put_ltp
        futures_basis = futures_ltp - strike
        spot_futures_basis = futures_ltp - spot_ltp if spot_ltp > 0 else 0
        
        # Calculate spreads for both strategies
        arb1_spread = futures_basis - synthetic_value  # Long Synthetic + Short Future
        arb2_spread = synthetic_value - futures_basis  # Short Synthetic + Long Future
        
        # Store spread history
        self.spread_history.append({
            "timestamp": datetime.now(),
            "arb1_spread": arb1_spread,
            "arb2_spread": arb2_spread,
            "synthetic": synthetic_value,
            "futures_basis": futures_basis
        })
        
        # Decision logic
        analysis = {
            "timestamp": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            "call_price": call_ltp,
            "put_price": put_ltp,
            "futures_price": futures_ltp,
            "spot_price": spot_ltp,
            "strike": strike,
            "synthetic_value": synthetic_value,
            "futures_basis": futures_basis,
            "spot_futures_basis": spot_futures_basis,
            "arb1_spread": arb1_spread,
            "arb2_spread": arb2_spread,
            "executable": False,
            "strategy": None,
            "reason": None,
            "expected_pnl_per_lot": 0
        }
        
        # Check for ARB1 opportunity (when futures > synthetic)
        if arb1_spread >= self.min_spread_threshold:
            if arb1_spread <= self.max_spread_threshold:
                analysis["executable"] = True
                analysis["strategy"] = "ARB1"
                analysis["reason"] = f"Futures overpriced vs synthetic by {arb1_spread:.2f} points"
                analysis["expected_pnl_per_lot"] = (arb1_spread * 75) - 23
            else:
                analysis["reason"] = f"ARB1 spread too wide ({arb1_spread:.2f}), likely data error"
        
        # Check for ARB2 opportunity (when synthetic > futures)
        elif arb2_spread >= self.min_spread_threshold:
            if arb2_spread <= self.max_spread_threshold:
                analysis["executable"] = True
                analysis["strategy"] = "ARB2"
                analysis["reason"] = f"Synthetic overpriced vs futures by {arb2_spread:.2f} points"
                analysis["expected_pnl_per_lot"] = (arb2_spread * 75) - 23
            else:
                analysis["reason"] = f"ARB2 spread too wide ({arb2_spread:.2f}), likely data error"
        
        # No opportunity
        else:
            best_spread = max(arb1_spread, arb2_spread)
            analysis["reason"] = f"No profitable opportunity. Best spread: {best_spread:.2f} points (Min required: {self.min_spread_threshold:.2f})"
        
        # Analyze trend if enough history
        if len(self.spread_history) >= 5:
            self.analyze_spread_trend(analysis)
        
        return analysis
    
    def analyze_spread_trend(self, analysis):
        """Analyze if spread is widening or narrowing"""
        recent_spreads = list(self.spread_history)[-5:]
        
        if analysis["strategy"] == "ARB1":
            spreads = [s["arb1_spread"] for s in recent_spreads]
        elif analysis["strategy"] == "ARB2":
            spreads = [s["arb2_spread"] for s in recent_spreads]
        else:
            return
        
        # Calculate trend
        trend = "stable"
        if len(spreads) >= 3:
            if spreads[-1] > spreads[-3]:
                trend = "widening"
            elif spreads[-1] < spreads[-3]:
                trend = "narrowing"
        
        analysis["spread_trend"] = trend
        
        # Adjust urgency based on trend
        if trend == "narrowing" and analysis["executable"]:
            analysis["urgency"] = "HIGH - Execute immediately, spread narrowing"
        elif trend == "widening" and analysis["executable"]:
            analysis["urgency"] = "MEDIUM - Can wait for better entry"
        else:
            analysis["urgency"] = "NORMAL"
    
    def log_analysis(self, analysis, logger):
        """Log analysis in trader-friendly format"""
        logger.info("=" * 60)
        logger.info("🔍 ARBITRAGE OPPORTUNITY ANALYSIS")
        logger.info("  Synthetic (C-P): %.2f | Futures Basis: %.2f", 
                   analysis["synthetic_value"], analysis["futures_basis"])
        logger.info("  ARB1 Spread (F-S): %.2f points", analysis["arb1_spread"])
        logger.info("  ARB2 Spread (S-F): %.2f points", analysis["arb2_spread"])
        logger.info("  Minimum Required: %.2f points", self.min_spread_threshold)
        
        if analysis["executable"]:
            logger.info("  ✅ OPPORTUNITY FOUND: %s", analysis["strategy"])
            logger.info("  Expected P&L/lot: ₹%.2f", analysis["expected_pnl_per_lot"])
            if "urgency" in analysis:
                logger.info("  Urgency: %s", analysis["urgency"])
        else:
            logger.info("  ❌ NO OPPORTUNITY: %s", analysis["reason"])
        logger.info("=" * 60)


# ================================================================================
# SECTION 4: MARKET CONDITIONS TRACKER
# ================================================================================
"""
Tracks and analyzes market conditions including:
- Spread history and moving averages
- Volatility measurements
- Market summaries for logging
- Real-time spread calculations
"""

class MarketConditions:
    """Track and log market conditions in trader-friendly format"""
    
    def __init__(self):
        self.spread_history = deque(maxlen=100)
        self.last_alert = None
        self.spread_ma = 0
        self.volatility = 0
        
    def calculate_spread(self, call_price, put_price, futures_price, strike, strategy="ARB2"):
        """Calculate current arbitrage spread"""
        synthetic = call_price - put_price
        futures_basis = futures_price - strike
        
        if strategy == "ARB2":
            return synthetic - futures_basis
        else:  # ARB1
            return futures_basis - synthetic
    
    def update_spread_history(self, spread):
        """Update spread history and calculate metrics"""
        self.spread_history.append(spread)
        if len(self.spread_history) >= 10:
            self.spread_ma = sum(list(self.spread_history)[-10:]) / 10
            if len(self.spread_history) >= 20:
                recent = list(self.spread_history)[-20:]
                self.volatility = max(recent) - min(recent)
    
    def get_market_summary(self, latest_data):
        """Generate trader-friendly market summary"""
        spot = latest_data["nifty_spot"].get("LastTradedPrice", 0)
        futures = latest_data["nifty_futures_sept2025"].get("LastTradedPrice", 0)
        call = latest_data["nifty_call_sept2025"].get("LastTradedPrice", 0)
        put = latest_data["nifty_put_sept2025"].get("LastTradedPrice", 0)
        
        if all([spot > 0, futures > 0, call > 0, put > 0]):
            strike = round_to_nearest_50(futures)
            spread = self.calculate_spread(call, put, futures, strike)
            self.update_spread_history(spread)
            basis = futures - spot
            
            return {
                "spot": spot,
                "futures": futures,
                "basis": basis,
                "call": call,
                "put": put,
                "synthetic": call - put,
                "spread": spread,
                "strike": strike,
                "spread_ma": self.spread_ma,
                "volatility": self.volatility
            }
        return None


# ================================================================================
# SECTION 5: FILE AND SESSION MANAGEMENT
# ================================================================================
"""
Handles all file operations including:
- Session folder creation with timestamps
- Saving trading data to JSON files
- Archiving session files
- Cleanup on program exit
"""

def create_session_folder():
    """Create a folder for this trading session"""
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    session_folder = f"arbitrage_strategy_run_details/session_{timestamp}"
    os.makedirs(session_folder, exist_ok=True)
    return session_folder


def save_session_files(session_folder=None):
    """Save all session files to the archive folder"""
    global latest_data, signal_logs, paper_trade_results
    
    if not session_folder:
        session_folder = create_session_folder()
    
    trading_logger.log_once("session_save", f"📁 Saving session files to: {session_folder}")
    
    files_to_save = [
        'arbitrage.log',
        'nifty_spot_and_futures.json',
        'arbitrage_signals.json',
        'paper_trades.json'
    ]
    
    try:
        with open('nifty_spot_and_futures.json', 'w') as f:
            json.dump(latest_data, f, indent=4)
        
        with open('arbitrage_signals.json', 'w') as f:
            json.dump(signal_logs, f, indent=4)
        
        with open('paper_trades.json', 'w') as f:
            json.dump(paper_trade_results, f, indent=4)
    except Exception as e:
        logger.error("Error saving final data: %s", str(e))
    
    for file in files_to_save:
        if os.path.exists(file):
            try:
                dest_path = os.path.join(session_folder, file)
                shutil.copy2(file, dest_path)
            except Exception as e:
                logger.error("Error saving %s: %s", file, str(e))
    
    summary = {
        "session_start": session_start_time.strftime('%Y-%m-%d %H:%M:%S'),
        "session_end": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        "strategy": "INTELLIGENT",
        "mode": "REAL_TRADING" if real_trading else "PAPER_TRADING",
        "lot_size": lot_size,
        "execution_time": timing,
        "strategy_executed": strategy_executed,
        "total_signals": len(signal_logs),
        "total_paper_trades": len(paper_trade_results),
        "min_spread_threshold": arbitrage_decision_engine.min_spread_threshold
    }
    
    summary_file = os.path.join(session_folder, 'session_summary.json')
    with open(summary_file, 'w') as f:
        json.dump(summary, f, indent=4)
    
    return session_folder


def cleanup_on_exit():
    """Cleanup function called on program exit - archives and cleans root"""
    logger.info("=" * 60)
    logger.info("🔴 SHUTTING DOWN ARBITRAGE SYSTEM")
    logger.info("=" * 60)
    
    session_folder = save_session_files()
    
    try:
        if 'soc' in globals() and soc:
            soc.disconnect()
            logger.info("✅ Socket connection closed")
    except Exception as e:
        logger.error("Error closing socket: %s", str(e))
    
    logger.info("📁 Session archived to: %s", session_folder)
    logger.info("🧹 Root directory cleaned - all files archived")
    logger.info("✅ Arbitrage system shutdown complete")
    logger.info("=" * 60)


def signal_handler(signum, frame):
    """Handle termination signals"""
    signal_names = {
        signal.SIGINT: 'SIGINT (Ctrl+C)',
        signal.SIGTERM: 'SIGTERM'
    }
    signal_name = signal_names.get(signum, f'Signal {signum}')
    logger.info("⚠️ Received %s - Initiating graceful shutdown", signal_name)
    cleanup_on_exit()
    sys.exit(0)


# ================================================================================
# SECTION 6: INITIALIZATION AND SETUP
# ================================================================================
"""
Initializes the trading system including:
- Directory structure creation
- Signal handlers registration
- Logging configuration
- Global variable initialization
"""

os.makedirs("arbitrage_strategy_run_details", exist_ok=True)
session_start_time = datetime.now()

atexit.register(cleanup_on_exit)
signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)


# ================================================================================
# SECTION 7: LOGGING CONFIGURATION
# ================================================================================
"""
Sets up comprehensive logging with:
- Color-coded console output
- Rotating file logs
- Custom formatters
"""

log_formatter = colorlog.ColoredFormatter(
    "%(log_color)s%(asctime)s - %(levelname)s - %(message)s",
    datefmt='%Y-%m-%d %H:%M:%S',
    log_colors={
        'DEBUG': 'cyan',
        'INFO': 'green',
        'WARNING': 'yellow',
        'ERROR': 'red',
        'CRITICAL': 'bold_red',
    }
)

file_handler = RotatingFileHandler('arbitrage.log', maxBytes=10*1024*1024, backupCount=5)
file_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s', datefmt='%Y-%m-%d %H:%M:%S'))

console_handler = colorlog.StreamHandler()
console_handler.setFormatter(log_formatter)

logger = logging.getLogger('ArbitrageLogger')
logger.setLevel(logging.INFO)
logger.addHandler(file_handler)
logger.addHandler(console_handler)

# Initialize enhanced systems
trading_logger = TradingLogger(logger)
market_tracker = MarketConditions()
latency_tracker = ExecutionLatencyTracker()
arbitrage_decision_engine = ArbitrageDecisionEngine(
    min_spread_threshold=5.0,  # Changed from 0.5 to 5.0 points
    max_spread_threshold=15.0  # Increased from 10.0 to 15.0 points
)


# ================================================================================
# SECTION 8: TRADING CONFIGURATION
# ================================================================================
"""
Core trading parameters including:
- Strategy timing settings
- Position sizing (lot size)
- API credentials for market data and trading
- Trading mode (real/paper)
"""

# Strategy Parameters - Now using intelligent decision
timing = "09:06"  # Time to START monitoring for opportunities
real_trading = False
lot_size = 300

# API Credentials
MARKET_API_KEY = "b3ddf1c528f8ad3a2b9544"
MARKET_API_SECRET = "Ulfx670@YN"
MARKET_SOURCE = "WEBAPI"
MARKET_ROOT_URL = "https://imt.irage.in"

INTERACTIVE_API_KEY = "77ba416f151fe9eb39e161"
INTERACTIVE_API_SECRET = "Jypk131#zP"
INTERACTIVE_SOURCE = "WEBAPI"
INTERACTIVE_ROOT_URL = "http://103.174.107.143:3000"
INTERACTIVE_CLIENT_ID = "D73"
INTERACTIVE_USER_ID = "D73"


# ================================================================================
# SECTION 9: GLOBAL VARIABLES
# ================================================================================
"""
System state variables including:
- Market data storage
- Position tracking
- Execution flags
- Monitoring states
"""

latest_data = {
    "nifty_spot": {},
    "nifty_futures_sept2025": {},
    "nifty_call_sept2025": {},
    "nifty_put_sept2025": {}
}

Instruments_1501 = [
    {'exchangeSegment': 1, 'exchangeInstrumentID': 26000},
    {'exchangeSegment': 2, 'exchangeInstrumentID': 53001},
]
Instruments_1502 = []

# Position and execution tracking
options_extracted = False
options_subscribed = False
options_extraction_in_progress = False
strategy_executed = False
strategy_execution_in_progress = False
call_instrument_id = None
put_instrument_id = None
signal_logs = []
paper_trade_results = []
position_open = False  # Track if position is open

# Exit strategy variables
exit_monitor_active = False
exit_triggered = False
position_entry_details = None
exit_threshold = 0.10
max_loss_threshold = -5.0
expiry_date = datetime(2025, 9, 30, 15, 30)

# Throttling variables
last_save_time = datetime.now()
last_strategy_check_time = datetime.now()
save_interval_seconds = 10
strategy_check_interval_seconds = 1


# ================================================================================
# SECTION 10: JSON FILE INITIALIZATION
# ================================================================================
"""
Initializes empty JSON files for data persistence
"""

def initialize_json_files():
    """Initialize empty JSON files before strategy execution"""
    files = ['nifty_spot_and_futures.json', 'arbitrage_signals.json', 'paper_trades.json']
    for file in files:
        if not os.path.exists(file):
            with open(file, 'w') as f:
                json.dump([], f, indent=4)


# ================================================================================
# SECTION 11: API CONNECTION MANAGEMENT
# ================================================================================
"""
Manages connections to:
- Market data API for real-time prices
- Interactive API for trade execution (when in real trading mode)
"""

xt_market = XTSConnect(
    apiKey=MARKET_API_KEY,
    secretKey=MARKET_API_SECRET,
    source=MARKET_SOURCE,
    root=MARKET_ROOT_URL
)

xt_interactive = XTSConnect(
    apiKey=INTERACTIVE_API_KEY,
    secretKey=INTERACTIVE_API_SECRET,
    source=INTERACTIVE_SOURCE,
    root=INTERACTIVE_ROOT_URL
)


def setup_connections():
    """Initialize market data and interactive connections"""
    global set_marketDataToken, set_muserID, set_interactiveToken, set_iuserID
    
    logger.info("🔌 Connecting to market data...")
    response = xt_market.marketdata_login()
    
    if response.get('type') == 'success':
        set_marketDataToken = response['result']['token']
        set_muserID = response['result']['userID']
        logger.info("✅ Market data connected successfully | User: %s", set_muserID)
    else:
        logger.error("❌ Market data connection failed: %s", response)
        return False
    
    if real_trading:
        logger.info("🔌 Connecting to trading API...")
        response = xt_interactive.interactive_login()
        if response.get('type') == 'success':
            set_interactiveToken = response['result']['token']
            set_iuserID = response['result']['userID']
            logger.info("✅ Trading API connected successfully | User: %s", set_iuserID)
        else:
            logger.error("❌ Trading API connection failed: %s", response)
            return False
    
    return True


# ================================================================================
# SECTION 12: HELPER FUNCTIONS
# ================================================================================
"""
Utility functions for:
- Price rounding for strike selection
- Data persistence to JSON files
"""

def round_to_nearest_50(price):
    """Round price to nearest 50 for strike selection"""
    return round(price / 50) * 50


def save_data_to_files(force=False):
    """Save all data to respective JSON files with throttling"""
    global last_save_time
    
    current_time = datetime.now()
    time_diff = (current_time - last_save_time).total_seconds()
    
    if force or time_diff >= save_interval_seconds:
        with open('nifty_spot_and_futures.json', 'w') as f:
            json.dump(latest_data, f, indent=4)
        
        with open('arbitrage_signals.json', 'w') as f:
            json.dump(signal_logs, f, indent=4)
        
        with open('paper_trades.json', 'w') as f:
            json.dump(paper_trade_results, f, indent=4)
        
        last_save_time = current_time
        if force:
            trading_logger.log_rate_limited("data_save", "💾 Data saved to files", interval=60)


# ================================================================================
# SECTION 13: POSITION MONITORING & EXIT MANAGEMENT
# ================================================================================
"""
Comprehensive position management including:
- Position entry tracking
- Real-time P&L monitoring
- Exit condition checking (convergence, stop loss, expiry)
- Position closure execution
"""

def initialize_position_tracking(entry_signals, execution_results):
    """Store position entry details for exit monitoring"""
    global position_entry_details, exit_monitor_active, position_open
    
    put_entry = call_entry = futures_entry = 0
    for result in execution_results:
        if "PE" in result["instrument"]:
            put_entry = result["avg_fill_price"]
        elif "CE" in result["instrument"]:
            call_entry = result["avg_fill_price"]
        elif "FUT" in result["instrument"]:
            futures_entry = result["avg_fill_price"]
    
    strike_price = round_to_nearest_50(futures_entry)
    
    # Determine strategy from signals
    strategy = "ARB1"
    for signal in entry_signals:
        if signal["strategy"] == "Arbitrage2":
            strategy = "ARB2"
            break
    
    position_entry_details = {
        "entry_time": datetime.now(),
        "strategy": strategy,
        "entry_prices": {
            "put": put_entry,
            "call": call_entry,
            "futures": futures_entry
        },
        "strike_price": strike_price,
        "entry_synthetic": call_entry - put_entry,
        "entry_futures_basis": futures_entry - strike_price,
        "entry_spread": (call_entry - put_entry) - (futures_entry - strike_price) if strategy == "ARB2" else (futures_entry - strike_price) - (call_entry - put_entry),
        "lots": lot_size,
        "quantity": lot_size * 75
    }
    
    exit_monitor_active = True
    position_open = True  # Mark position as open
    
    # Determine spread direction
    spread_direction = "POSITIVE" if position_entry_details["entry_spread"] > 0 else "NEGATIVE"
    
    logger.info("=" * 60)
    logger.info("📊 POSITION TRACKING INITIALIZED")
    logger.info("  Strategy: %s | Lots: %d", position_entry_details["strategy"], lot_size)
    logger.info("  Entry Spread: %.2f points (%s)", position_entry_details["entry_spread"], spread_direction)
    
    if spread_direction == "POSITIVE":
        logger.info("  Exit Strategy: Target convergence to 0 or stop at 2x (%.2f)", 
                   position_entry_details["entry_spread"] * 2)
    else:
        logger.info("  Exit Strategy: Hold for further negative movement")
    
    logger.info("  Exit Method: Direction-based convergence or expiry")
    logger.info("=" * 60)
    logger.info("🔍 MONITOR LOGS: Exit monitoring started at %s", datetime.now().strftime('%H:%M:%S'))


def monitor_exit_conditions():
    """Monitor arbitrage spread convergence based on entry direction"""
    global exit_triggered, exit_monitor_active
    
    if not exit_monitor_active or exit_triggered or not position_entry_details:
        return
    
    current_time = time.time()
    
    # Get current prices
    call_ltp = latest_data["nifty_call_sept2025"].get("LastTradedPrice", 0)
    put_ltp = latest_data["nifty_put_sept2025"].get("LastTradedPrice", 0)
    futures_ltp = latest_data["nifty_futures_sept2025"].get("LastTradedPrice", 0)
    
    if call_ltp <= 0 or put_ltp <= 0 or futures_ltp <= 0:
        return
    
    # Calculate the ACTUAL arbitrage spread
    strike_price = position_entry_details["strike_price"]
    
    # Synthetic position value
    synthetic_value = call_ltp - put_ltp
    
    # Futures basis (should converge to 0 at expiry)
    futures_basis = futures_ltp - strike_price
    
    # Calculate current spread based on strategy
    if position_entry_details["strategy"] == "ARB2":
        # Short Synthetic + Long Future
        # We profit when: (C-P) - (F-K) converges to 0
        current_spread = synthetic_value - futures_basis
    else:  # ARB1
        # Long Synthetic + Short Future
        # We profit when: (F-K) - (C-P) converges to 0
        current_spread = futures_basis - synthetic_value
    
    # Calculate P&L
    entry_spread = position_entry_details["entry_spread"]
    spread_captured = entry_spread - current_spread  # How much spread we've captured
    current_pnl = spread_captured * position_entry_details["quantity"]
    pnl_per_lot = current_pnl / position_entry_details["lots"] if position_entry_details["lots"] > 0 else 0
    
    # Determine spread direction
    spread_direction = "POSITIVE" if entry_spread > 0 else "NEGATIVE"
    
    # Log current spread at intervals
    if current_time - trading_logger.last_position_update >= trading_logger.position_update_interval:
        logger.info("=" * 60)
        logger.info("🔍 MONITOR LOGS: ARBITRAGE POSITION STATUS")
        logger.info("  Strategy: %s | Lots: %d | Entry Direction: %s", 
                   position_entry_details["strategy"], 
                   position_entry_details["lots"],
                   spread_direction)
        logger.info("  Synthetic (C-P): %.2f", synthetic_value)
        logger.info("  Futures Basis (F-K): %.2f", futures_basis)
        logger.info("  Current Spread: %.2f points", current_spread)
        logger.info("  Entry Spread: %.2f points", entry_spread)
        logger.info("  Spread Captured: %.2f points", spread_captured)
        logger.info("  Current P&L: ₹%s | Per Lot: ₹%s", 
                   "{:,.2f}".format(current_pnl), "{:,.2f}".format(pnl_per_lot))
        
        # Show exit strategy based on direction
        if entry_spread > 0:
            logger.info("  Exit Strategy: Target 0 or Stop at 2x (%.2f)", entry_spread * 2)
            if abs(current_spread) < 0.5:
                logger.info("  🎯 Status: NEAR TARGET (Ready to exit)")
            elif current_spread >= entry_spread * 1.5:
                logger.warning("  ⚠️ Status: APPROACHING STOP LOSS")
            elif spread_captured > 0:
                logger.info("  ✅ Status: PROFITABLE (Spread converging)")
            else:
                logger.info("  ⏳ Status: WAITING FOR CONVERGENCE")
        else:
            logger.info("  Exit Strategy: Hold for further negative movement")
            if current_spread <= entry_spread - abs(entry_spread) * 0.5:
                logger.info("  🎯 Status: GOOD PROFIT (Consider exit)")
            elif current_spread > 0:
                logger.warning("  ⚠️ Status: ADVERSE MOVEMENT (Holding)")
            else:
                logger.info("  ⏳ Status: HOLDING POSITION")
        
        # Time to expiry
        time_to_expiry = expiry_date - datetime.now()
        if time_to_expiry.days <= 1:
            logger.warning("  ⏰ TIME TO EXPIRY: %s (Will exit soon)", str(time_to_expiry).split('.')[0])
        else:
            logger.info("  Time to expiry: %d days", time_to_expiry.days)
        
        logger.info("=" * 60)
        trading_logger.last_position_update = current_time
    
    # Check exit conditions
    check_exit_conditions_improved(current_spread, spread_captured, current_pnl, {
        "call": call_ltp,
        "put": put_ltp,
        "futures": futures_ltp,
        "synthetic": synthetic_value,
        "futures_basis": futures_basis
    })


def check_exit_conditions_improved(current_spread, spread_captured, current_pnl, prices):
    """
    Enhanced Exit Conditions for Arbitrage based on spread direction:
    
    For POSITIVE entry spread:
    1. EXIT at convergence (spread → 0) 
    2. STOP LOSS if spread moves to 2x entry spread adversely
    
    For NEGATIVE entry spread:
    1. Only EXIT when spread moves further negative (more profit)
    2. Hold if spread moves adversely (towards positive)
    """
    global exit_triggered
    
    exit_reason = None
    entry_spread = position_entry_details["entry_spread"]
    
    # Determine if entry spread was positive or negative
    if entry_spread > 0:
        # POSITIVE ENTRY SPREAD LOGIC
        logger.debug("Entry was POSITIVE spread: %.2f", entry_spread)
        
        # EXIT CONDITION 1: Spread converged to near zero (TARGET)
        if abs(current_spread) <= 0.10:
            exit_reason = "CONVERGENCE_TO_ZERO"
            logger.info("=" * 60)
            logger.info("🎯 TARGET ACHIEVED: Spread converged to zero!")
            logger.info("  Entry Spread: %.2f → Current: %.2f", entry_spread, current_spread)
            logger.info("  Profit Captured: %.2f points", spread_captured)
            logger.info("=" * 60)
        
        # EXIT CONDITION 2: Adverse movement to 2x entry spread
        elif current_spread >= (entry_spread * 2):
            exit_reason = "STOP_LOSS_2X"
            logger.warning("=" * 60)
            logger.warning("🛑 STOP LOSS: Spread moved to 2x entry!")
            logger.warning("  Entry: %.2f → Current: %.2f (2x threshold: %.2f)", 
                          entry_spread, current_spread, entry_spread * 2)
            logger.warning("  Loss: %.2f points", spread_captured)
            logger.warning("=" * 60)
    
    else:
        # NEGATIVE ENTRY SPREAD LOGIC
        logger.debug("Entry was NEGATIVE spread: %.2f", entry_spread)
        
        # Only exit if spread moved MORE negative (more profit)
        if current_spread <= (entry_spread - abs(entry_spread) * 0.8):
            exit_reason = "NEGATIVE_TARGET_ACHIEVED"
            logger.info("=" * 60)
            logger.info("🎯 NEGATIVE SPREAD TARGET: Captured sufficient profit!")
            logger.info("  Entry: %.2f → Current: %.2f", entry_spread, current_spread)
            logger.info("  Profit: %.2f points", abs(spread_captured))
            logger.info("=" * 60)
        
        # Don't exit if spread moves adversely (towards positive)
        elif current_spread > 0:
            logger.debug("Holding position - Negative spread moved positive (adverse)")
            # No exit, just hold
    
    # EXPIRY EXIT: Always exit near expiry regardless of spread
    if datetime.now() >= expiry_date - timedelta(hours=1):
        exit_reason = "EXPIRY_CONVERGENCE"
        logger.warning("⏰ EXPIRY EXIT - Closing position before expiry")
        logger.info("  Final Spread: %.2f | P&L: ₹%s", 
                   current_spread, "{:,.2f}".format(current_pnl))
    
    # Execute exit if any condition triggered
    if exit_reason:
        # Track exit latency
        latency_tracker.start_timer("exit_execution")
        execute_exit_improved(exit_reason, current_spread, spread_captured, current_pnl, prices)
        exit_latency = latency_tracker.end_timer("exit_execution")
        logger.info("⚡ Exit executed in %.2f ms", exit_latency)


def execute_exit_improved(reason, current_spread, spread_captured, current_pnl, prices):
    """Execute exit with detailed P&L breakdown"""
    global exit_triggered, exit_monitor_active, strategy_executed, position_open
    
    if exit_triggered:
        return
    
    exit_triggered = True
    exit_monitor_active = False
    position_open = False  # Mark position as closed
    
    logger.info("=" * 60)
    logger.info("🔍 MONITOR LOGS: EXECUTING ARBITRAGE EXIT")
    logger.info("  Exit Reason: %s", reason)
    logger.info("  Entry Spread: %.2f points", position_entry_details["entry_spread"])
    logger.info("  Exit Spread: %.2f points", current_spread)
    logger.info("  Spread Captured: %.2f points", spread_captured)
    logger.info("  Gross P&L: ₹%s", "{:,.2f}".format(current_pnl))
    
    # Calculate expected vs actual
    expected_capture = abs(position_entry_details["entry_spread"])
    actual_capture = spread_captured
    capture_efficiency = (actual_capture / expected_capture * 100) if expected_capture > 0 else 0
    
    logger.info("  Capture Efficiency: %.1f%%", capture_efficiency)
    
    if capture_efficiency >= 90:
        logger.info("  Result: ✅ EXCELLENT ARBITRAGE EXECUTION")
    elif capture_efficiency >= 70:
        logger.info("  Result: ✅ GOOD ARBITRAGE EXECUTION")
    elif capture_efficiency >= 50:
        logger.info("  Result: ⚠️ MODERATE ARBITRAGE EXECUTION")
    else:
        logger.warning("  Result: ❌ POOR ARBITRAGE EXECUTION")
    
    logger.info("=" * 60)
    logger.info("🔍 MONITOR LOGS: Position closed, monitoring stopped")
    
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    # Generate exit signals based on strategy
    if position_entry_details["strategy"] == "ARB2":
        # Closing Short Synthetic + Long Future position
        exit_signals = [
            create_signal("Exit_ARB2", "NIFTY 30SEP2025 PE", put_instrument_id,
                         "SELL", prices["put"], prices["put"] - 0.25, 
                         position_entry_details["quantity"], timestamp),
            create_signal("Exit_ARB2", "NIFTY 30SEP2025 CE", call_instrument_id,
                         "BUY", prices["call"], prices["call"] + 0.25,
                         position_entry_details["quantity"], timestamp),
            create_signal("Exit_ARB2", "NIFTY FUT (Sept 2025)", 53001,
                         "SELL", prices["futures"], prices["futures"] - 0.25,
                         position_entry_details["quantity"], timestamp)
        ]
    else:  # ARB1
        # Closing Long Synthetic + Short Future position
        exit_signals = [
            create_signal("Exit_ARB1", "NIFTY 30SEP2025 CE", call_instrument_id,
                         "SELL", prices["call"], prices["call"] - 0.25,
                         position_entry_details["quantity"], timestamp),
            create_signal("Exit_ARB1", "NIFTY 30SEP2025 PE", put_instrument_id,
                         "BUY", prices["put"], prices["put"] + 0.25,
                         position_entry_details["quantity"], timestamp),
            create_signal("Exit_ARB1", "NIFTY FUT (Sept 2025)", 53001,
                         "BUY", prices["futures"], prices["futures"] + 0.25,
                         position_entry_details["quantity"], timestamp)
        ]
    
    # Execute exit trades
    if real_trading:
        logger.info("Executing REAL exit trades...")
        # Add real trading execution here
    else:
        logger.info("Executing PAPER exit trades...")
        exit_results = execute_arbitrage_paper_trades(exit_signals, "EXIT", logger)
        
    # Calculate final P&L including costs
    calculate_final_arbitrage_pnl(spread_captured, current_pnl)
    
    # Save exit details
    save_exit_details_improved(reason, current_spread, spread_captured, current_pnl, prices)
    
    # Reset for next trade
    strategy_executed = False
    logger.info("✅ Position closed successfully. Ready for next arbitrage opportunity.")


def calculate_final_arbitrage_pnl(spread_captured, gross_pnl):
    """Calculate final P&L for arbitrage position"""
    logger.info("-" * 60)
    logger.info("💰 FINAL ARBITRAGE P&L")
    
    # Estimate transaction costs
    quantity = position_entry_details["quantity"]
    lots = position_entry_details["lots"]
    
    # Approximate costs (can be refined based on actual broker charges)
    brokerage = lots * 20 * 2  # Entry + Exit
    stt = quantity * 0.01  # Simplified
    other_charges = lots * 10
    
    total_costs = brokerage + stt + other_charges
    net_pnl = gross_pnl - total_costs
    
    logger.info("  Spread Captured: %.2f points", spread_captured)
    logger.info("  Gross P&L: ₹%s", "{:,.2f}".format(gross_pnl))
    logger.info("  Est. Transaction Costs: ₹%s", "{:,.2f}".format(total_costs))
    logger.info("  NET P&L: ₹%s", "{:,.2f}".format(net_pnl))
    logger.info("  Per Lot: ₹%s", "{:,.2f}".format(net_pnl / lots if lots > 0 else 0))
    
    if net_pnl > 0:
        logger.info("  🎉 PROFITABLE ARBITRAGE COMPLETED")
    else:
        logger.warning("  ❌ ARBITRAGE RESULTED IN LOSS")
    
    logger.info("-" * 60)


def save_exit_details_improved(reason, final_spread, spread_captured, final_pnl, prices):
    """Save detailed exit information"""
    exit_details = {
        "exit_time": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        "exit_reason": reason,
        "position_duration": str(datetime.now() - position_entry_details["entry_time"]),
        "entry_spread": position_entry_details["entry_spread"],
        "entry_spread_direction": "POSITIVE" if position_entry_details["entry_spread"] > 0 else "NEGATIVE",
        "exit_spread": final_spread,
        "spread_captured": spread_captured,
        "capture_percentage": (spread_captured / abs(position_entry_details["entry_spread"]) * 100) if position_entry_details["entry_spread"] != 0 else 0,
        "final_pnl": final_pnl,
        "exit_prices": {
            "call": prices["call"],
            "put": prices["put"],
            "futures": prices["futures"],
            "synthetic": prices["synthetic"],
            "futures_basis": prices["futures_basis"]
        }
    }
    
    exit_log_file = "arbitrage_exits.json"
    try:
        with open(exit_log_file, 'r') as f:
            exit_logs = json.load(f)
    except:
        exit_logs = []
    
    exit_logs.append(exit_details)
    
    with open(exit_log_file, 'w') as f:
        json.dump(exit_logs, f, indent=4)
    
    logger.info("Exit details saved to %s", exit_log_file)


# ================================================================================
# SECTION 14: PAPER TRADING ENGINE
# ================================================================================
"""
Simulates realistic trade execution including:
- Order fill simulation with slippage
- Multiple fill slices
- Chase algorithms for limit orders
- P&L calculation with transaction costs
- Millisecond latency tracking
"""

def calculate_arbitrage_pnl_correctly(execution_results, strategy_type):
    """Calculate arbitrage P&L based on price differentials"""
    
    put_price = call_price = futures_price = 0
    put_qty = call_qty = futures_qty = 0
    strike_price = None
    
    for result in execution_results:
        if "PE" in result["instrument"]:
            put_price = result["avg_fill_price"]
            put_qty = result["filled_qty"]
            if not strike_price and "NIFTY" in result["instrument"]:
                strike_price = round_to_nearest_50(latest_data["nifty_futures_sept2025"].get("LastTradedPrice", 24850))
        elif "CE" in result["instrument"]:
            call_price = result["avg_fill_price"]
            call_qty = result["filled_qty"]
        elif "FUT" in result["instrument"]:
            futures_price = result["avg_fill_price"]
            futures_qty = result["filled_qty"]
    
    min_qty = min(put_qty, call_qty, futures_qty)
    min_lots = min_qty / 75
    
    if not strike_price:
        strike_price = round_to_nearest_50(futures_price)
    
    synthetic_value = call_price - put_price
    futures_basis = futures_price - strike_price
    
    # Calculate arbitrage spread based on strategy type
    if strategy_type == "ARB1":
        arbitrage_spread = futures_basis - synthetic_value
    elif strategy_type == "ARB2":
        arbitrage_spread = synthetic_value - futures_basis
    elif strategy_type == "EXIT":
        arbitrage_spread = abs(synthetic_value - futures_basis)
    else:
        arbitrage_spread = 0
    
    gross_pnl = arbitrage_spread * min_qty if strategy_type != "EXIT" else 0
    
    total_premium_value = (put_price + call_price) * min_qty
    brokerage = min_qty * 3 * 0.01
    stt = call_price * min_qty * 0.001
    exchange_charges = total_premium_value * 0.0000345
    gst = (brokerage + exchange_charges) * 0.18
    stamp_duty = total_premium_value * 0.00003
    
    total_costs = brokerage + stt + exchange_charges + gst + stamp_duty
    net_pnl = gross_pnl - total_costs
    
    return {
        "strike_price": strike_price,
        "synthetic_value": synthetic_value,
        "futures_basis": futures_basis,
        "arbitrage_spread": arbitrage_spread,
        "gross_pnl": gross_pnl,
        "transaction_costs": total_costs,
        "net_pnl": net_pnl,
        "lots_executed": min_lots,
        "pnl_per_lot": net_pnl / min_lots if min_lots > 0 else 0
    }


def execute_arbitrage_paper_trades(signals, strategy_prefix, logger):
    """Execute paper trades with enhanced logging and latency tracking"""
    global paper_trade_results
    
    # Start overall execution timing
    latency_tracker.start_timer("total_execution")
    
    logger.info("=" * 60)
    logger.info("🎯 EXECUTING %s ARBITRAGE (PAPER)", strategy_prefix)
    
    summary = market_tracker.get_market_summary(latest_data)
    if summary:
        logger.info("📊 Market Conditions:")
        logger.info("  Spot-Futures Basis: %.2f points", summary["basis"])
        logger.info("  Synthetic (C-P): %.2f", summary["synthetic"])
        logger.info("  Current Spread: %.2f points", summary["spread"])
        if summary["volatility"] > 0:
            logger.info("  Spread Volatility: %.2f points", summary["volatility"])
    
    logger.info("📝 Order Details: %d lots (%d qty per leg)", lot_size, lot_size * 75)
    logger.info("=" * 60)
    
    def simulate_order_fill_with_chasing(signal, max_chase_attempts=5):
        # Track individual order latency
        order_start = time.perf_counter()
        
        total_filled = 0
        remaining_qty = signal["quantity"]
        all_fills = []
        chase_attempt = 0
        current_limit_price = signal["limit_price"]
        
        while remaining_qty > 0 and chase_attempt < max_chase_attempts:
            chase_attempt += 1
            
            if signal["action"] == "BUY":
                current_limit_price += 0.25 * chase_attempt
            else:
                current_limit_price -= 0.25 * chase_attempt
            
            fill_probability = 0.60 + (0.08 * chase_attempt)
            
            while remaining_qty > 0:
                slice_size = min(random.randint(750, 3750), remaining_qty)
                
                if random.random() < fill_probability:
                    fill_price = current_limit_price + random.uniform(-0.05, 0.05)
                    all_fills.append({
                        "qty": slice_size,
                        "price": round(fill_price, 2),
                        "chase_attempt": chase_attempt
                    })
                    total_filled += slice_size
                    remaining_qty -= slice_size
                else:
                    break
            
            time.sleep(0.05)
        
        # Calculate order latency
        order_latency_ms = (time.perf_counter() - order_start) * 1000
        
        return {
            "instrument": signal["instrument"],
            "instrument_ltp": signal["ltp"],
            "action": signal["action"],
            "requested_qty": signal["quantity"],
            "filled_qty": total_filled,
            "pending_qty": remaining_qty,
            "fills": all_fills,
            "avg_fill_price": round(sum(f["qty"] * f["price"] for f in all_fills) / total_filled, 2) if total_filled > 0 else 0,
            "chase_attempts": chase_attempt,
            "fill_percentage": round((total_filled / signal["quantity"]) * 100, 2),
            "execution_latency_ms": order_latency_ms
        }
    
    # Track parallel execution timing
    latency_tracker.start_timer("parallel_orders")
    
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = [executor.submit(simulate_order_fill_with_chasing, signal) for signal in signals]
        results = [future.result() for future in futures]
    
    parallel_latency = latency_tracker.end_timer("parallel_orders")
    total_latency = latency_tracker.end_timer("total_execution")
    
    min_filled_qty = min(r["filled_qty"] for r in results)
    min_filled_lots = min_filled_qty / 75
    
    logger.info("-" * 60)
    logger.info("📋 FILL SUMMARY:")
    
    for i, result in enumerate(results):
        icon = "🟢" if result["fill_percentage"] == 100 else "🟡" if result["fill_percentage"] >= 90 else "🔴"
        logger.info("%s %s %s: Filled %d/%d (%.1f%%)",
                   icon,
                   result["instrument"][:25].ljust(25),
                   result["action"],
                   result["filled_qty"],
                   result["requested_qty"],
                   result["fill_percentage"])
    
    # Add latency report
    logger.info("-" * 60)
    logger.info("⚡ EXECUTION LATENCY:")
    logger.info("  Total Execution Time: %.2f ms", total_latency)
    logger.info("  Parallel Order Time: %.2f ms", parallel_latency)
    
    for i, result in enumerate(results):
        logger.info("  %s: %.2f ms", 
                   result["instrument"][:30].ljust(30),
                   result["execution_latency_ms"])
    
    pnl_details = calculate_arbitrage_pnl_correctly(results, strategy_prefix)
    
    if strategy_prefix != "EXIT":
        logger.info("-" * 60)
        logger.info("💹 ARBITRAGE ANALYSIS (Using %d lots):", min_filled_lots)
        logger.info("  Strike Price:        %d", pnl_details["strike_price"])
        logger.info("  Synthetic Value:     %.2f", pnl_details["synthetic_value"])
        logger.info("  Futures Basis:       %.2f", pnl_details["futures_basis"])
        logger.info("  Arbitrage Spread:    %.2f points", pnl_details["arbitrage_spread"])
        logger.info("-" * 60)
        logger.info("💰 P&L BREAKDOWN:")
        logger.info("  Gross P&L:           ₹%s", "{:,.2f}".format(pnl_details["gross_pnl"]))
        logger.info("  Transaction Costs:   ₹%s", "{:,.2f}".format(pnl_details["transaction_costs"]))
        logger.info("  NET P&L:             ₹%s", "{:,.2f}".format(pnl_details["net_pnl"]))
        logger.info("  P&L per Lot:         ₹%s", "{:,.2f}".format(pnl_details["pnl_per_lot"]))
        
        if pnl_details["net_pnl"] > 0:
            logger.info("  Result: ✅ PROFITABLE ARBITRAGE")
        else:
            logger.warning("  Result: ❌ NEGATIVE ARBITRAGE")
    
    for i, result in enumerate(results):
        unfilled_qty = result["filled_qty"] - min_filled_qty
        if unfilled_qty > 0:
            unfilled_lots = unfilled_qty / 75
            logger.warning("  ⚠️ UNHEDGED %s: %d lots (CANCEL IN REAL)",
                         result["instrument"][:20],
                         unfilled_lots)
    
    logger.info("=" * 60)
    
    paper_trade_results.append({
        "strategy": strategy_prefix,
        "timestamp": signals[0]["timestamp"],
        "requested_lots": lot_size,
        "arbitrage_lots": min_filled_lots,
        "execution_results": results,
        "arbitrage_details": pnl_details,
        "latency_metrics": {
            "total_execution_ms": total_latency,
            "parallel_orders_ms": parallel_latency,
            "individual_orders_ms": [r["execution_latency_ms"] for r in results]
        },
        "pnl_summary": {
            "gross_pnl": round(pnl_details["gross_pnl"], 2),
            "net_pnl": round(pnl_details["net_pnl"], 2),
            "pnl_per_lot": round(pnl_details["pnl_per_lot"], 2),
            "arbitrage_spread": round(pnl_details["arbitrage_spread"], 2)
        }
    })
    
    return results


# ================================================================================
# SECTION 15: ARBITRAGE STRATEGY EXECUTION
# ================================================================================
"""
Strategy execution functions for:
- ARB1: Long Synthetic + Short Future
- ARB2: Short Synthetic + Long Future
Includes validation, signal generation, and trade execution
"""

def arbitrage1_strategy(real_trading=False):
    """Strategy 1: Long Synthetic Future + Short Normal Future"""
    global signal_logs, strategy_execution_in_progress, position_open
    
    if strategy_execution_in_progress:
        return False
    
    # Check if position is already open
    if position_open:
        logger.warning("❌ ARB1 BLOCKED: Position already open")
        return False
    
    # VALIDATION - Don't execute if spread is negative
    call_ltp = latest_data["nifty_call_sept2025"].get("LastTradedPrice", 0)
    put_ltp = latest_data["nifty_put_sept2025"].get("LastTradedPrice", 0)
    futures_ltp = latest_data["nifty_futures_sept2025"].get("LastTradedPrice", 0)
    
    if not validate_arbitrage_data(call_ltp, put_ltp, futures_ltp, "ARBITRAGE1"):
        return False
    
    strike = round_to_nearest_50(futures_ltp)
    synthetic = call_ltp - put_ltp
    futures_basis = futures_ltp - strike
    spread = futures_basis - synthetic  # For ARB1
    
    if spread < 5.0:  # Changed from 0.5 to 5.0
        logger.error("❌ ARB1 BLOCKED: Insufficient spread (%.2f points)", spread)
        logger.info("  Required minimum: 5.0 points")
        return False
    
    strategy_execution_in_progress = True
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    quantity = lot_size * 75
    
    # Track strategy execution latency
    latency_tracker.start_timer("arb1_strategy_execution")
    
    signals = [
        create_signal("Arbitrage1", "NIFTY 30SEP2025 CE", call_instrument_id, 
                     "BUY", call_ltp, call_ltp + 0.25, quantity, timestamp),
        create_signal("Arbitrage1", "NIFTY 30SEP2025 PE", put_instrument_id,
                     "SELL", put_ltp, put_ltp - 0.25, quantity, timestamp),
        create_signal("Arbitrage1", "NIFTY FUT (Sept 2025)", 53001,
                     "SELL", futures_ltp, futures_ltp - 0.25, quantity, timestamp)
    ]
    
    execution_results = execute_signals(signals, "ARB1", real_trading)
    
    strategy_latency = latency_tracker.end_timer("arb1_strategy_execution")
    logger.info("⚡ ARB1 strategy executed in %.2f ms", strategy_latency)
    
    if execution_results:
        initialize_position_tracking(signals, execution_results)
    
    signal_logs.extend(signals)
    save_data_to_files(force=True)
    strategy_execution_in_progress = False
    return True


def arbitrage2_strategy(real_trading=False):
    """Strategy 2: Short Synthetic Future + Long Normal Future"""
    global signal_logs, strategy_execution_in_progress, position_open
    
    if strategy_execution_in_progress:
        return False
    
    # Check if position is already open
    if position_open:
        logger.warning("❌ ARB2 BLOCKED: Position already open")
        return False
    
    # VALIDATION - Don't execute if spread is negative
    call_ltp = latest_data["nifty_call_sept2025"].get("LastTradedPrice", 0)
    put_ltp = latest_data["nifty_put_sept2025"].get("LastTradedPrice", 0)
    futures_ltp = latest_data["nifty_futures_sept2025"].get("LastTradedPrice", 0)
    
    if not validate_arbitrage_data(call_ltp, put_ltp, futures_ltp, "ARBITRAGE2"):
        return False
    
    strike = round_to_nearest_50(futures_ltp)
    synthetic = call_ltp - put_ltp
    futures_basis = futures_ltp - strike
    spread = synthetic - futures_basis  # For ARB2
    
    if spread < 5.0:  # Changed from 0.5 to 5.0
        logger.error("❌ ARB2 BLOCKED: Insufficient spread (%.2f points)", spread)
        logger.info("  Required minimum: 5.0 points")
        return False
    
    strategy_execution_in_progress = True
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    quantity = lot_size * 75
    
    # Track strategy execution latency
    latency_tracker.start_timer("arb2_strategy_execution")
    
    signals = [
        create_signal("Arbitrage2", "NIFTY 30SEP2025 PE", put_instrument_id,
                     "BUY", put_ltp, put_ltp + 0.25, quantity, timestamp),
        create_signal("Arbitrage2", "NIFTY 30SEP2025 CE", call_instrument_id,
                     "SELL", call_ltp, call_ltp - 0.25, quantity, timestamp),
        create_signal("Arbitrage2", "NIFTY FUT (Sept 2025)", 53001,
                     "BUY", futures_ltp, futures_ltp + 0.25, quantity, timestamp)
    ]
    
    execution_results = execute_signals(signals, "ARB2", real_trading)
    
    strategy_latency = latency_tracker.end_timer("arb2_strategy_execution")
    logger.info("⚡ ARB2 strategy executed in %.2f ms", strategy_latency)
    
    if execution_results:
        initialize_position_tracking(signals, execution_results)
    
    signal_logs.extend(signals)
    save_data_to_files(force=True)
    strategy_execution_in_progress = False
    return True


def validate_arbitrage_data(call_ltp, put_ltp, futures_ltp, strategy_name):
    """Validate if all required data is available for arbitrage"""
    if call_ltp <= 0 or put_ltp <= 0 or futures_ltp <= 0:
        logger.error("❌ %s PRE-CHECK FAILED: Missing prices", strategy_name)
        return False
    
    if call_instrument_id is None or put_instrument_id is None:
        logger.error("❌ %s PRE-CHECK FAILED: Missing instrument IDs", strategy_name)
        return False
    
    logger.info("✅ %s PRE-CHECK PASSED", strategy_name)
    return True


def create_signal(strategy, instrument, instrument_id, action, ltp, limit_price, quantity, timestamp):
    """Create a signal dictionary"""
    return {
        "strategy": strategy,
        "instrument": instrument,
        "exchangeSegment": "NSEFO",
        "exchangeInstrumentID": instrument_id,
        "action": action,
        "ltp": ltp,
        "limit_price": limit_price,
        "quantity": quantity,
        "timestamp": timestamp
    }


def execute_signals(signals, strategy_prefix, real_trading):
    """Execute signals based on trading mode"""
    if real_trading:
        logger.info("Real trading execution not implemented in this version")
        return None
    else:
        return execute_arbitrage_paper_trades(signals, strategy_prefix, logger)


# ================================================================================
# SECTION 16: INTELLIGENT STRATEGY CHECKER
# ================================================================================
"""
Main strategy execution logic that:
- Checks if strategy should be executed
- Verifies no open positions exist
- Analyzes market for opportunities
- Executes appropriate arbitrage strategy
"""

def check_strategy_execution(futures_ltp):
    """Intelligent strategy execution based on market conditions"""
    global strategy_executed, strategy_execution_in_progress, exit_monitor_active, position_open
    
    # Never execute if position is already open or being executed
    if strategy_executed or strategy_execution_in_progress or exit_monitor_active or position_open:
        trading_logger.log_rate_limited("position_status",
            "📌 Position active or in progress. Monitoring only.",
            interval=120)
        return
    
    current_time = datetime.now()
    current_time_str = current_time.strftime('%H:%M')
    
    # Only analyze after specified time
    if current_time_str < timing:
        trading_logger.log_rate_limited("waiting_for_time",
            f"⏰ Market analysis starts at {timing}. Current: {current_time_str}",
            interval=60)
        return
    
    # Perform intelligent arbitrage analysis
    if time.time() - arbitrage_decision_engine.last_analysis_time >= arbitrage_decision_engine.analysis_interval:
        
        # Get option prices
        call_ltp = latest_data["nifty_call_sept2025"].get("LastTradedPrice", 0)
        put_ltp = latest_data["nifty_put_sept2025"].get("LastTradedPrice", 0)
        
        if call_ltp <= 0 or put_ltp <= 0:
            trading_logger.log_rate_limited("waiting_for_options",
                f"⏳ Waiting for option prices (C:{call_ltp:.2f}, P:{put_ltp:.2f})", 
                interval=10)
            return
        
        # Analyze current opportunity
        analysis = arbitrage_decision_engine.analyze_arbitrage_opportunity(
            latest_data, call_instrument_id, put_instrument_id
        )
        
        # Log analysis periodically (only opportunities or 10% of non-opportunities)
        if analysis["executable"] or random.random() < 0.1:
            arbitrage_decision_engine.log_analysis(analysis, logger)
        
        # Make execution decision
        if analysis["executable"]:
            # Double-check no position is open
            if position_open:
                logger.warning("⚠️ Skipping - Position already open")
                return
            
            # Double-check expected P&L
            if analysis["expected_pnl_per_lot"] < 10:
                logger.warning("⚠️ Skipping - Expected P&L too low: ₹%.2f per lot", 
                             analysis["expected_pnl_per_lot"])
            else:
                logger.info("🚀 EXECUTING ARBITRAGE")
                logger.info("  Strategy: %s", analysis["strategy"])
                logger.info("  Reason: %s", analysis["reason"])
                logger.info("  Expected P&L: ₹%.2f per lot", analysis["expected_pnl_per_lot"])
                
                # Execute the appropriate strategy
                if analysis["strategy"] == "ARB1":
                    arbitrage1_strategy(real_trading=real_trading)
                elif analysis["strategy"] == "ARB2":
                    arbitrage2_strategy(real_trading=real_trading)
                
                strategy_executed = True
        else:
            # Log why we're not executing (rate limited)
            trading_logger.log_rate_limited("no_opportunity",
                f"⏳ {analysis['reason']}",
                interval=30)
        
        arbitrage_decision_engine.last_analysis_time = time.time()


# ================================================================================
# SECTION 17: OPTIONS EXTRACTION
# ================================================================================
"""
Extracts ATM option instrument IDs from the exchange
based on the current futures price
"""

def extract_atm_options(strike_price, expiry_date='30Sep2025'):
    """Extract ATM options details for given strike price"""
    global options_extracted, Instruments_1502, options_subscribed, options_extraction_in_progress
    global call_instrument_id, put_instrument_id
    
    if options_extracted or options_extraction_in_progress:
        return {"call_id": call_instrument_id, "put_id": put_instrument_id, "strike": strike_price}
    
    options_extraction_in_progress = True
    logger.info("📋 Extracting ATM options for strike=%s, expiry=%s", strike_price, expiry_date)
    
    try:
        put_response = xt_market.get_option_symbol(
            exchangeSegment=2, series='OPTIDX', symbol='NIFTY',
            expiryDate=expiry_date, optionType='PE', strikePrice=strike_price
        )
        if not put_response['result']:
            logger.error("No PUT option found for strike=%s", strike_price)
            options_extraction_in_progress = False
            return None
        put_instrument_id = put_response['result'][0]['ExchangeInstrumentID']
        logger.info("  PUT Option ID: %s", put_instrument_id)
    except Exception as e:
        logger.error("Error fetching PUT option: %s", str(e))
        options_extraction_in_progress = False
        return None
    
    try:
        call_response = xt_market.get_option_symbol(
            exchangeSegment=2, series='OPTIDX', symbol='NIFTY',
            expiryDate=expiry_date, optionType='CE', strikePrice=strike_price
        )
        if not call_response['result']:
            logger.error("No CALL option found for strike=%s", strike_price)
            options_extraction_in_progress = False
            return None
        call_instrument_id = call_response['result'][0]['ExchangeInstrumentID']
        logger.info("  CALL Option ID: %s", call_instrument_id)
    except Exception as e:
        logger.error("Error fetching CALL option: %s", str(e))
        options_extraction_in_progress = False
        return None
    
    if call_instrument_id and put_instrument_id and not options_subscribed:
        Instruments_1502 = [
            {"exchangeSegment": 2, "exchangeInstrumentID": put_instrument_id},
            {"exchangeSegment": 2, "exchangeInstrumentID": call_instrument_id}
        ]
        
        try:
            response = xt_market.send_subscription(Instruments=Instruments_1502, xtsMessageCode=1502)
            logger.info("✅ Options subscription successful")
            options_subscribed = True
            options_extracted = True
        except Exception as e:
            logger.error("Error subscribing to options: %s", str(e))
            options_extraction_in_progress = False
            return None
    
    options_extraction_in_progress = False
    return {"call_id": call_instrument_id, "put_id": put_instrument_id, "strike": strike_price}


# ================================================================================
# SECTION 18: MARKET DATA CALLBACKS
# ================================================================================
"""
Socket callbacks for processing real-time market data
Handles futures, spot, and options price updates
"""

def on_connect():
    """Callback for socket connection"""
    logger.info("✅ Market Data Socket connected!")
    try:
        response = xt_market.send_subscription(Instruments=Instruments_1501, xtsMessageCode=1501)
        logger.info("  Subscription: %s", response.get('description', 'Success'))
    except Exception as e:
        logger.error("Subscription error: %s", str(e))


def on_message1501_json_full(data):
    """Process futures/spot with reduced logging"""
    global options_extracted, strategy_executed, last_strategy_check_time
    
    try:
        message = json.loads(data) if isinstance(data, str) else data
        segment = message.get('ExchangeSegment')
        instrument_id = message.get('ExchangeInstrumentID')
        touchline = message.get('Touchline', {})
        
        output = process_touchline_data(touchline, message.get('ExchangeTimeStamp', 0))
        
        if segment == 1 and instrument_id == 26000:
            latest_data["nifty_spot"] = output
            
        elif segment == 2 and instrument_id == 53001:
            latest_data["nifty_futures_sept2025"] = output
            
            if exit_monitor_active and not exit_triggered:
                monitor_exit_conditions()
            
            if not options_extracted and not options_extraction_in_progress and output["LastTradedPrice"] > 0:
                atm_strike = output["RoundedPrice"]
                trading_logger.log_once("options_extraction", 
                    f"📋 Extracting ATM options at strike: {atm_strike}")
                extract_atm_options(atm_strike)
            
            if not strategy_executed and not strategy_execution_in_progress:
                current_time = datetime.now()
                time_diff = (current_time - last_strategy_check_time).total_seconds()
                
                if time_diff >= strategy_check_interval_seconds:
                    check_strategy_execution(output["LastTradedPrice"])
                    last_strategy_check_time = current_time
        
        # Periodic market snapshot
        current_time = time.time()
        if current_time - trading_logger.last_market_snapshot >= trading_logger.market_snapshot_interval:
            summary = market_tracker.get_market_summary(latest_data)
            if summary:
                logger.info("📈 MARKET SNAPSHOT: Spot: %.2f | Futures: %.2f | Basis: %.2f | Spread: %.2f",
                           summary["spot"], summary["futures"], summary["basis"], summary["spread"])
                trading_logger.last_market_snapshot = current_time
        
        save_data_to_files(force=False)
        
    except Exception as e:
        logger.error("Error processing 1501 message: %s", str(e))


def on_message1502_json_full(data):
    """Process options with reduced logging"""
    try:
        message = json.loads(data) if isinstance(data, str) else data
        segment = message.get('ExchangeSegment')
        instrument_id = message.get('ExchangeInstrumentID')
        touchline = message.get('Touchline', {})
        
        output = process_touchline_data(touchline, message.get('ExchangeTimeStamp', 0))
        
        if segment == 2:
            if instrument_id == put_instrument_id:
                latest_data['nifty_put_sept2025'] = output
                trading_logger.log_rate_limited("put_price", 
                    f"📉 PUT: {output['LastTradedPrice']:.2f}", interval=30)
                    
            elif instrument_id == call_instrument_id:
                latest_data['nifty_call_sept2025'] = output
                trading_logger.log_rate_limited("call_price",
                    f"📈 CALL: {output['LastTradedPrice']:.2f}", interval=30)
        
        # Don't monitor exit here - already done in 1501 callback
        # This prevents duplicate monitoring logs
        
        save_data_to_files(force=False)
        
    except Exception as e:
        logger.error("Error processing 1502 message: %s", str(e))


def process_touchline_data(touchline, timestamp):
    """Process touchline data into standardized format"""
    bid_info = touchline.get('BidInfo', {})
    ask_info = touchline.get('AskInfo', {})
    ltp = touchline.get('LastTradedPrice', 0)
    
    return {
        "LastTradedPrice": ltp,
        "BidPrice": bid_info.get('Price', 0),
        "AskPrice": ask_info.get('Price', 0),
        "BidQty": bid_info.get('Size', 0),
        "AskQty": ask_info.get('Size', 0),
        "Open": touchline.get('Open', 0),
        "High": touchline.get('High', 0),
        "Low": touchline.get('Low', 0),
        "Close": touchline.get('Close', 0),
        "LastUpdateTime": datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d %H:%M:%S'),
        "RoundedPrice": round_to_nearest_50(ltp),
        "ATMValue": round_to_nearest_50(ltp)
    }


def on_disconnect():
    """Callback for socket disconnection"""
    logger.info("❌ Market Data Socket disconnected!")
    save_data_to_files(force=True)


def on_error(data):
    """Callback for errors"""
    logger.error("⚠️ Market Data Error: %s", data)


# ================================================================================
# SECTION 19: MAIN EXECUTION
# ================================================================================
"""
Main program entry point that:
- Initializes the trading system
- Establishes API connections
- Sets up market data socket
- Runs the main event loop
"""

if __name__ == "__main__":
    logger.info("=" * 60)
    logger.info("🚀 ARBITRAGE SYSTEM STARTED - INTELLIGENT MODE v2.1")
    logger.info("  Session Start: %s", session_start_time.strftime('%Y-%m-%d %H:%M:%S'))
    logger.info("  Strategy: INTELLIGENT (Auto-selects ARB1/ARB2)")
    logger.info("  Mode: %s", "REAL TRADING" if real_trading else "PAPER TRADING")
    logger.info("  Monitoring Start Time: %s", timing)
    logger.info("  Lot Size: %d", lot_size)
    logger.info("  Min Spread Threshold: %.2f points", arbitrage_decision_engine.min_spread_threshold)
    logger.info("  Features: Millisecond latency tracking, Direction-based exits")
    logger.info("=" * 60)
    
    initialize_json_files()
    
    if not setup_connections():
        logger.error("Failed to setup connections. Exiting.")
        cleanup_on_exit()
        exit(1)
    
    try:
        soc = MDSocket_io(set_marketDataToken, set_muserID)
        
        soc.on_connect = on_connect
        soc.on_message1501_json_full = on_message1501_json_full
        soc.on_message1502_json_full = on_message1502_json_full
        soc.on_disconnect = on_disconnect
        soc.on_error = on_error
        
        el = soc.get_emitter()
        el.on('connect', on_connect)
        el.on('1501-json-full', on_message1501_json_full)
        el.on('1502-json-full', on_message1502_json_full)
        el.on('disconnect', on_disconnect)
        el.on('error', on_error)
        
        logger.info("📡 Connecting to market data socket...")
        soc.connect()
        
    except KeyboardInterrupt:
        logger.info("⚠️ Keyboard interrupt received")
        cleanup_on_exit()
    except Exception as e:
        logger.error("Unexpected error: %s", str(e))
        cleanup_on_exit()
        raise




