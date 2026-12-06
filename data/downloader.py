import pandas as pd

from config.settings import HISTORY_CANDLES
from data.candle_validator import validate_ohlcv, TIMEFRAME_MS


def _empty_result(timeframe):
    """Return a valid empty result when no closed candles are available."""

    report = {
        "input_rows": 0,
        "valid_rows": 0,
        "invalid_structure_rows": 0,
        "missing_intervals": 0,
        "duplicate_timestamps": 0,
        "invalid_numeric_rows": 0,
        "invalid_timestamp_rows": 0,
        "misaligned_timestamps": 0,
        "invalid_price_rows": 0,
        "timeframe": timeframe,
    }

    df = pd.DataFrame(columns=[
        "timestamp", "open", "high",
        "low", "close", "volume", "datetime",
    ])

    return df, report


def fetch_candles(exchange, symbol, timeframe, limit=100, since=None):
    """Fetch and validate closed OHLCV candles."""

    if timeframe not in TIMEFRAME_MS:
        raise ValueError(f"Unsupported timeframe: {timeframe}")

    if limit < 2:
        raise ValueError("Limit must be at least 2")

    params = {
        "timeframe": timeframe,
        "limit": min(limit, HISTORY_CANDLES),
    }

    if since is not None:
        params["since"] = int(since)

    rows = exchange.fetch_ohlcv(symbol, **params)

    if not rows:
        return _empty_result(timeframe)

    now_ms = exchange.milliseconds()
    interval = TIMEFRAME_MS[timeframe]

    closed_rows = []

    for row in rows:
        # Preserve malformed structures for the validator to report.
        if isinstance(row, (str, bytes, dict)):
            closed_rows.append(row)
            continue

        try:
            if len(row) != 6:
                closed_rows.append(row)
                continue
        except (TypeError, ValueError):
            closed_rows.append(row)
            continue

        # Preserve invalid timestamps for validator reporting.
        try:
            candle_open = int(row[0])
        except (TypeError, ValueError, OverflowError, IndexError, KeyError):
            closed_rows.append(row)
            continue

        if candle_open + interval <= now_ms:
            closed_rows.append(row)

    if not closed_rows:
        return _empty_result(timeframe)

    df, report = validate_ohlcv(closed_rows, timeframe)

    df["datetime"] = pd.to_datetime(
        df["timestamp"], unit="ms", utc=True
    )

    return df, report
