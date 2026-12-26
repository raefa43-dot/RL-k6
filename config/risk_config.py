# Provisional research assumptions only.
# These values are NOT authorization for live trading.

INITIAL_CAPITAL = 1000.0

RISK_PER_TRADE_PERCENT = 0.5
# Portfolio-wide limits are reserved for a future concurrent multi-symbol simulator.
# The current per-symbol backtest runs one position at a time.
MAX_PORTFOLIO_RISK_PERCENT = 2.0
MAX_OPEN_POSITIONS = 5
MAX_POSITION_PERCENT = 100.0

# Cost assumptions for simulation; validate and calibrate later.
FEE_RATE = 0.001
SLIPPAGE_RATE = 0.0005

# Real order execution remains disabled.
ENABLE_LIVE_ORDERS = False
