"""Structural and numeric OHLCV quality checks."""
import math
import numpy as np
import pandas as pd

def inspect_ohlcv(frame, max_missing_fraction=0.0):
    required = ["timestamp", "open", "high", "low", "close", "volume"]
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("frame must be DataFrame")
    if isinstance(max_missing_fraction, bool) or not isinstance(max_missing_fraction, (int, float)):
        raise TypeError("max_missing_fraction must be numeric")
    if not math.isfinite(max_missing_fraction) or not 0 <= max_missing_fraction < 1:
        raise ValueError("invalid missing fraction")
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise ValueError(f"missing columns: {missing}")
    data = frame[required].copy()
    boolean_timestamp = data["timestamp"].map(lambda value: isinstance(value, (bool, np.bool_)))
    price_columns = ["open", "high", "low", "close", "volume"]
    boolean_prices = data[price_columns].apply(
        lambda column: column.map(lambda value: isinstance(value, (bool, np.bool_)))
    ).any(axis=1)
    timestamps = pd.to_numeric(data["timestamp"], errors="coerce")
    numeric = data[price_columns].apply(pd.to_numeric, errors="coerce")
    finite = numeric.apply(lambda column: column.map(lambda value: math.isfinite(value) if pd.notna(value) else False))
    invalid_rows_mask = (boolean_timestamp | boolean_prices | timestamps.isna()
                         | ~timestamps.map(lambda value: math.isfinite(value) if pd.notna(value) else False)
                         | ~finite.all(axis=1))
    invalid_rows = int(invalid_rows_mask.sum())
    duplicate_timestamps = int(timestamps.duplicated().sum())
    timestamps_ordered = bool(timestamps.is_monotonic_increasing)
    prices = numeric[["open", "high", "low", "close"]]
    bad_ohlc_mask = (
        (prices <= 0).any(axis=1)
        | (prices["high"] < prices[["open", "close", "low"]].max(axis=1))
        | (prices["low"] > prices[["open", "close", "high"]].min(axis=1))
    )
    invalid_volume = int((numeric["volume"] < 0).sum())
    invalid_ohlc_rows = int(bad_ohlc_mask.sum())
    rows = len(data)
    missing_fraction = invalid_rows / max(rows, 1)
    acceptable = (rows > 0 and missing_fraction <= max_missing_fraction and duplicate_timestamps == 0
                  and timestamps_ordered and invalid_ohlc_rows == 0 and invalid_volume == 0)
    return {"rows": rows, "invalid_rows": invalid_rows, "missing_fraction": missing_fraction,
            "duplicate_timestamps": duplicate_timestamps, "timestamps_ordered": timestamps_ordered,
            "invalid_ohlc_rows": invalid_ohlc_rows, "negative_volume_rows": invalid_volume,
            "acceptable": acceptable}
