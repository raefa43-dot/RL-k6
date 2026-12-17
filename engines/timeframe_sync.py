import numbers

import numpy as np
import pandas as pd

from data.candle_validator import TIMEFRAME_MS


REQUIRED_COLUMNS = [
    "timestamp", "open", "high", "low", "close", "volume"
]


def aggregate_asof(df, source_timeframe, target_timeframe, as_of_ms):
    """
    Aggregate the target candle using only source candles
    fully closed by as_of_ms. Reject incomplete or invalid coverage.
    """

    if not isinstance(source_timeframe, str) or source_timeframe not in TIMEFRAME_MS:
        raise ValueError("Unsupported source timeframe")

    if not isinstance(target_timeframe, str) or target_timeframe not in TIMEFRAME_MS:
        raise ValueError("Unsupported target timeframe")

    source_ms = TIMEFRAME_MS[source_timeframe]
    target_ms = TIMEFRAME_MS[target_timeframe]

    if source_ms >= target_ms or target_ms % source_ms:
        raise ValueError("Invalid timeframe relationship")

    if isinstance(as_of_ms, bool) or not isinstance(as_of_ms, numbers.Integral) or as_of_ms <= 0:
        raise ValueError("as_of_ms must be a positive integer")
    as_of_ms = int(as_of_ms)

    if not isinstance(df, pd.DataFrame) or df.empty:
        raise ValueError("A non-empty source candle DataFrame is required")

    if df.columns.has_duplicates:
        raise ValueError("Source candle columns must be unique")

    missing = set(REQUIRED_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")

    if df["timestamp"].map(
        lambda value: isinstance(value, (bool, np.bool_))
    ).any():
        raise ValueError(
            "Boolean values are not valid source candle inputs: timestamp"
        )

    data = df[REQUIRED_COLUMNS].copy()

    data["timestamp"] = pd.to_numeric(
        data["timestamp"], errors="coerce"
    )

    if data["timestamp"].isna().any():
        raise ValueError("Invalid source timestamps")

    timestamps = data["timestamp"].to_numpy(dtype=float)

    if not np.isfinite(timestamps).all():
        raise ValueError("Invalid source timestamps")

    if (timestamps < 0).any() or (timestamps % 1 != 0).any():
        raise ValueError("Source timestamps must be non-negative integers")

    if (data["timestamp"] > np.iinfo(np.int64).max).any():
        raise ValueError("Source timestamps exceed the supported int64 range")

    data["timestamp"] = data["timestamp"].astype("int64")

    # Only candles fully closed by the decision time are relevant.
    closed = data[
        data["timestamp"] + source_ms <= as_of_ms
    ].copy()

    if closed.empty:
        raise ValueError("No source candles closed by as_of_ms")

    if (closed["timestamp"] % source_ms != 0).any():
        raise ValueError("Source timestamps are not aligned")

    if closed["timestamp"].duplicated().any():
        raise ValueError("Duplicate source timestamps")

    # The last candle expected to have closed at this decision time.
    expected_latest_ts = (
        (as_of_ms // source_ms) * source_ms
    ) - source_ms

    actual_latest_ts = int(closed["timestamp"].max())

    if actual_latest_ts != expected_latest_ts:
        raise ValueError(
            "Incomplete source coverage: latest expected candle is missing"
        )

    target_start = (
        expected_latest_ts // target_ms
    ) * target_ms
    target_end = target_start + target_ms

    period = closed[
        (closed["timestamp"] >= target_start)
        & (closed["timestamp"] < target_end)
    ].sort_values("timestamp")

    expected_count = (
        (expected_latest_ts - target_start) // source_ms
    ) + 1

    expected_timestamps = [
        target_start + i * source_ms
        for i in range(expected_count)
    ]

    actual_timestamps = period["timestamp"].tolist()

    if actual_timestamps != expected_timestamps:
        raise ValueError(
            "Incomplete source coverage: missing or unexpected candles"
        )

    # Validate OHLCV only for candles that contribute to this target candle.
    for column in ("open", "high", "low", "close", "volume"):
        if period[column].map(
            lambda value: isinstance(value, (bool, np.bool_))
        ).any():
            raise ValueError(
                f"Boolean values are not valid source candle inputs: {column}"
            )
        period[column] = pd.to_numeric(
            period[column], errors="coerce"
        )

    numeric = period[
        ["open", "high", "low", "close", "volume"]
    ].to_numpy(dtype=float)

    if not np.isfinite(numeric).all():
        raise ValueError("Source data contains invalid numeric values")

    prices = period[["open", "high", "low", "close"]]

    if (prices <= 0).any().any():
        raise ValueError("OHLC prices must be positive")

    if (period["volume"] < 0).any():
        raise ValueError("Volume cannot be negative")

    required_high = prices[["open", "close", "low"]].max(axis=1)
    if (period["high"] < required_high).any():
        raise ValueError("Invalid OHLC: high is below another price")

    required_low = prices[["open", "close", "high"]].min(axis=1)
    if (period["low"] > required_low).any():
        raise ValueError("Invalid OHLC: low is above another price")

    return {
        "timestamp": target_start,
        "open": float(period["open"].iloc[0]),
        "high": float(period["high"].max()),
        "low": float(period["low"].min()),
        "close": float(period["close"].iloc[-1]),
        "volume": float(period["volume"].sum()),
        "is_complete": as_of_ms >= target_end,
        "as_of_ms": as_of_ms,
        "source_candles": len(period),
    }
