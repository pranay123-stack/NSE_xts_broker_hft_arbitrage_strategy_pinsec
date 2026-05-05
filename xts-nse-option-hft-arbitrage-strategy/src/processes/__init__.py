"""
New Processes - Simplified Single-Responsibility Architecture
=============================================================

Data Flow:
    Strategy ←→ Market Data (subscriptions + ticks)
    Strategy → OMS (signals)
    OMS → RMS (risk requests)
    RMS → OMS (risk responses)
    OMS → Execution (execution requests)
    Execution → OMS (execution responses)
    OMS → Strategy (strategy updates)
    OMS → Position Manager (position updates)

Redis Streams:
    xts:subscriptions      - Strategy → Market Data
    xts:ticks              - Market Data → Strategy
    xts:signals            - Strategy → OMS
    xts:risk_requests      - OMS → RMS
    xts:risk_responses     - RMS → OMS
    xts:execution_requests - OMS → Execution
    xts:execution_responses- Execution → OMS
    xts:strategy_updates   - OMS → Strategy
    xts:position_updates   - OMS → Position Manager

Usage:
    # Start each process
    python -m src.processes.market_data_process.run
    python -m src.processes.strategy_process.run
    python -m src.processes.oms_process.run
    python -m src.processes.rms_process.run
    python -m src.processes.execution_process.run
    python -m src.processes.position_manager_process.run
"""
