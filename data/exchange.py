import ccxt

from config.settings import EXCHANGE_ID, MARKET_TYPE
from config.markets import SYMBOLS


def create_exchange():
    """Create a public Binance Spot client. No API keys or trading methods."""
    if EXCHANGE_ID != "binance":
        raise ValueError(f"Unsupported exchange: {EXCHANGE_ID}")

    exchange = ccxt.binance({
        "enableRateLimit": True,
        "timeout": 30000,
        "options": {
            "defaultType": MARKET_TYPE,
            # RL-k6 is Spot-only: do not request restricted Futures endpoints.
            "fetchMarkets": {
                "types": ["spot"],
            },
        },
    })

    # Binance's documented market-data-only host serves public Spot endpoints
    # without authentication. RL-k6 uses public candles/market metadata only.
    exchange.urls["api"]["public"] = "https://data-api.binance.vision/api/v3"
    return exchange


def load_spot_markets(exchange):
    """Load public Spot market metadata only."""
    markets = exchange.load_markets()

    if not markets:
        raise RuntimeError("Exchange returned an empty Spot market list")

    return markets


def check_symbols(exchange, symbols=None):
    """Check whether configured pairs exist and are active Spot markets."""
    symbols = symbols or SYMBOLS
    markets = exchange.markets

    results = {}

    for symbol in symbols:
        market = markets.get(symbol)

        if market is None:
            results[symbol] = "NOT_FOUND"
        elif market.get("spot") is not True:
            results[symbol] = "NOT_SPOT"
        elif market.get("active") is False:
            results[symbol] = "INACTIVE"
        else:
            results[symbol] = "AVAILABLE"

    return results
