# RL-k6

Quantitative cryptocurrency research platform for Binance Spot markets.

## Project principles

- Research and historical validation first.
- Live order execution is disabled.
- Market data is validated before analysis.
- Only closed candles are used in analysis.
- Current market state and probabilistic forecasts are separate outputs.
- Forecasts are probabilistic estimates, not guarantees.
- Strategy performance must be evaluated out of sample.
- Backtest profitability alone is not evidence of a reliable strategy.

## Current capabilities

- Binance Spot market data retrieval through CCXT.
- OHLCV validation and incremental historical data storage.
- Closed-candle filtering and timeframe synchronization.
- Technical feature engineering.
- Adaptive market regime classification.
- Forecast target and dataset preparation.
- Local Flask dashboard.
- Automated unit tests for core data and analysis components.

## Current limitations

- No trained machine-learning forecasting model yet.
- No completed automated trading strategy.
- No live order execution.
- GitHub Actions automation has not yet been configured.

## Safety

API credentials are not required for public market-data retrieval.
Never commit API keys, secrets, local market data, or private reports.

## Development environment

Python, CCXT, pandas, NumPy, and Flask.

## Testing

Run the test suite with:

    python -m unittest discover -s tests -v
