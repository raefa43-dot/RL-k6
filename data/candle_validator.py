import numpy as np
import pandas as pd


OHLCV_COLUMNS = [
    "timestamp",
    "open",
    "high",
    "low",
    "close",
    "volume",
]

TIMEFRAME_MS = {
    "15m": 15 * 60 * 1000,
    "30m": 30 * 60 * 1000,
    "1h": 60 * 60 * 1000,
    "4h": 4 * 60 * 60 * 1000,
}


def validate_ohlcv(rows, timeframe):
    """
    Validate CCXT OHLCV rows.

    Returns:
        cleaned_dataframe, validation_report

    Invalid and misaligned timestamps are excluded.
    Gaps and duplicates are reported separately.
    """

    if not isinstance(timeframe, str) or timeframe not in TIMEFRAME_MS:
        raise ValueError(f"Unsupported timeframe: {timeframe}")

    if rows is None:
        raise ValueError("No candle data received")

    try:
        rows = list(rows)
    except TypeError as exc:
        raise ValueError("Candle rows must be iterable") from exc

    if not rows:
        raise ValueError("No candle data received")

    original_count = len(rows)
    structurally_valid_rows = []

    for row in rows:
        if isinstance(row, (str, bytes, dict)):
            continue

        try:
            values = list(row)
        except (TypeError, ValueError):
            continue

        if len(values) == len(OHLCV_COLUMNS):
            structurally_valid_rows.append(values)

    invalid_structure_rows = (
        original_count - len(structurally_valid_rows)
    )

    if not structurally_valid_rows:
        raise ValueError(
            "No rows with valid OHLCV structure remain "
            f"(invalid_structure_rows={invalid_structure_rows})"
        )

    boolean_rows = [
        any(isinstance(value, (bool, np.bool_)) for value in row)
        for row in structurally_valid_rows
    ]

    df = pd.DataFrame(
        structurally_valid_rows,
        columns=OHLCV_COLUMNS,
    )
    df.loc[boolean_rows, OHLCV_COLUMNS] = np.nan

    for column in OHLCV_COLUMNS:
        df[column] = pd.to_numeric(df[column], errors="coerce")

    df = df.replace([np.inf, -np.inf], np.nan)

    invalid_numeric_rows = int(df.isna().any(axis=1).sum())

    interval = TIMEFRAME_MS[timeframe]

    timestamp_values = df["timestamp"]

    valid_timestamp = (
        timestamp_values.notna()
        & (timestamp_values >= 0)
        & (timestamp_values % 1 == 0)
        & (timestamp_values < 2**63)
    )

    invalid_timestamp_rows = int((~valid_timestamp).sum())

    misaligned_mask = (
        valid_timestamp
        & (timestamp_values % interval != 0)
    )
    misaligned_timestamps = int(misaligned_mask.sum())

    # Keep only valid, non-negative, integer, aligned timestamps.
    df = df.loc[valid_timestamp & ~misaligned_mask].copy()

    if df.empty:
        raise ValueError(
            "No rows with valid aligned timestamps remain"
        )

    df["timestamp"] = df["timestamp"].astype("int64")

    df = df.sort_values("timestamp")

    duplicate_count = int(
        df["timestamp"].duplicated().sum()
    )

    df = df.drop_duplicates(
        subset="timestamp",
        keep="last",
    )

    positive_prices = (
        (df["open"] > 0)
        & (df["high"] > 0)
        & (df["low"] > 0)
        & (df["close"] > 0)
    )

    valid_ohlc = (
        (df["high"] >= df[["open", "close", "low"]].max(axis=1))
        & (df["low"] <= df[["open", "close", "high"]].min(axis=1))
        & (df["volume"] >= 0)
    )

    invalid_price_rows = int(
        (~(positive_prices & valid_ohlc)).sum()
    )

    df = df.loc[positive_prices & valid_ohlc].copy()
    df = df.reset_index(drop=True)

    gaps = 0

    if len(df) > 1:
        differences = df["timestamp"].diff().dropna()
        gaps = int((differences > interval).sum())

    report = {
        "input_rows": original_count,
        "valid_rows": len(df),
        "invalid_structure_rows": invalid_structure_rows,
        "invalid_numeric_rows": invalid_numeric_rows,
        "invalid_timestamp_rows": invalid_timestamp_rows,
        "misaligned_timestamps": misaligned_timestamps,
        "invalid_price_rows": invalid_price_rows,
        "duplicate_timestamps": duplicate_count,
        "missing_intervals": gaps,
        "timeframe": timeframe,
    }

    if df.empty:
        raise ValueError(f"No valid candles remain: {report}")

    return df, report
