from pathlib import Path

# RL-k6 - Central settings

PROJECT_NAME = "RL-k6"
PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "storage"
REPORTS_DIR = PROJECT_ROOT / "reports"

EXCHANGE_ID = "binance"
MARKET_TYPE = "spot"
QUOTE_CURRENCY = "USDT"

# Research and simulation only
ENABLE_LIVE_ORDERS = False
ENABLE_PAPER_TRADING = False

TIMEFRAMES = ["15m", "30m", "1h", "4h"]

HISTORY_CANDLES = 3000
FORECAST_HORIZON = 20

LOG_LEVEL = "INFO"

for directory in (DATA_DIR, REPORTS_DIR):
    directory.mkdir(parents=True, exist_ok=True)
