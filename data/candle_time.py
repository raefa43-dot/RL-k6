import math
import numbers
import time

import pandas as pd

from .candle_validator import TIMEFRAME_MS


def filter_closed_candles(df, timeframe, now_ms=None):
    """
    Return a copy containing only candles whose closing time has passed.

    Candle timestamps represent the candle opening time.
    A candle is closed when timestamp + timeframe duration <= now_ms.
    """
    if not isinstance(timeframe, str) or timeframe not in TIMEFRAME_MS:
        raise ValueError(f"Unsupported timeframe: {timeframe}")

    if not isinstance(df, pd.DataFrame):
        raise TypeError("df must be a pandas DataFrame")

    if "timestamp" not in df.columns:
        raise ValueError("DataFrame must contain a timestamp column")

    if now_ms is None:
        now_ms = time.time() * 1000

    if isinstance(now_ms, bool) or not isinstance(now_ms, numbers.Real):
        raise TypeError("now_ms must be a finite number")

    if not math.isfinite(now_ms):
        raise ValueError("now_ms must be a finite number")

    if df["timestamp"].map(
        lambda value: isinstance(value, (bool,))
    ).any():
        raise ValueError("invalid timestamps: timestamps cannot contain boolean values")

    timestamps = pd.to_numeric(df["timestamp"], errors="coerce")

    if (
        timestamps.isna().any()
        or not timestamps.map(math.isfinite).all()
        or (timestamps < 0).any()
        or (timestamps % 1 != 0).any()
    ):
        raise ValueError("invalid timestamps: timestamps must be finite non-negative integers")

    interval_ms = TIMEFRAME_MS[timeframe]
    if (timestamps >= 2**63 - interval_ms).any():
        raise ValueError("timestamps exceed the supported int64 range")
    closed_mask = timestamps + interval_ms <= now_ms

    return df.loc[closed_mask].copy()
