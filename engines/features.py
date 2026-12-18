import numbers

import numpy as np
import pandas as pd

from data.candle_validator import TIMEFRAME_MS


REQUIRED_COLUMNS = [
    "timestamp", "open", "high", "low", "close", "volume"
]


def build_features(df, timeframe):
    """
    Build causal quantitative features from closed OHLCV candles.

    The caller is responsible for providing closed candles only.
    No future rows are used in any calculation.
    Warm-up values remain NaN.
    """

    if not isinstance(timeframe, str) or timeframe not in TIMEFRAME_MS:
        raise ValueError(f"Unsupported timeframe: {timeframe}")

    if not isinstance(df, pd.DataFrame) or df.empty:
        raise ValueError("A non-empty DataFrame is required")

    if not df.index.is_unique:
        raise ValueError("Input index must be unique")

    if df.columns.duplicated().any():
        raise ValueError("Input columns must be unique")

    missing = set(REQUIRED_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")

    data = df[REQUIRED_COLUMNS].copy()

    has_boolean_values = any(
        data[column].map(
            lambda value: isinstance(value, (bool, np.bool_))
        ).any()
        for column in REQUIRED_COLUMNS
    )
    if has_boolean_values:
        raise ValueError("Boolean values are not valid OHLCV inputs")

    for column in REQUIRED_COLUMNS:
        data[column] = pd.to_numeric(data[column], errors="coerce")

    values = data.to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("Input contains invalid numeric values")

    timestamp_values = data["timestamp"].tolist()
    max_int64 = np.iinfo(np.int64).max
    invalid_timestamp = False
    for value in timestamp_values:
        if isinstance(value, numbers.Integral):
            if value < 0 or value > max_int64:
                invalid_timestamp = True
                break
        elif isinstance(value, numbers.Real):
            if (
                not np.isfinite(value)
                or value < 0
                or not float(value).is_integer()
                or value >= 2**63
            ):
                invalid_timestamp = True
                break
        else:
            invalid_timestamp = True
            break

    if invalid_timestamp:
        raise ValueError("Timestamps must be non-negative integers within int64 range")

    data["timestamp"] = data["timestamp"].astype("int64")

    interval = TIMEFRAME_MS[timeframe]
    ts = data["timestamp"]

    if (ts % interval != 0).any():
        raise ValueError("Timestamps are not aligned to timeframe")

    differences = ts.diff().dropna()

    if (differences <= 0).any():
        raise ValueError("Timestamps must be strictly increasing")

    if (differences != interval).any():
        raise ValueError("Input contains missing candle intervals")

    prices = data[["open", "high", "low", "close"]]

    if (prices <= 0).any().any():
        raise ValueError("OHLC prices must be positive")

    if (data["volume"] < 0).any():
        raise ValueError("Volume cannot be negative")

    if (
        data["high"]
        < prices[["open", "close", "low"]].max(axis=1)
    ).any():
        raise ValueError("Invalid OHLC high")

    if (
        data["low"]
        > prices[["open", "close", "high"]].min(axis=1)
    ).any():
        raise ValueError("Invalid OHLC low")

    result = data.copy()

    close = data["close"]
    open_price = data["open"]
    high = data["high"]
    low = data["low"]
    volume = data["volume"]

    # Returns
    one_period_return = close.pct_change(fill_method=None)

    result["return_1"] = one_period_return
    result["return_5"] = close.pct_change(5, fill_method=None)
    result["return_20"] = close.pct_change(20, fill_method=None)

    # Historical volatility
    result["volatility_10"] = (
        one_period_return.rolling(10, min_periods=10).std(ddof=0)
    )
    result["volatility_20"] = (
        one_period_return.rolling(20, min_periods=20).std(ddof=0)
    )

    # Exponential moving averages
    for period in (10, 20, 50):
        ema = close.ewm(
            span=period,
            adjust=False,
            min_periods=period,
        ).mean()

        result[f"ema_{period}"] = ema
        result[f"close_to_ema_{period}"] = close / ema - 1

    result["ema_spread_10_20"] = (
        result["ema_10"] / result["ema_20"] - 1
    )

    # True range and ATR
    previous_close = close.shift(1)

    true_range = pd.concat(
        [
            high - low,
            (high - previous_close).abs(),
            (low - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)

    result["atr_14"] = true_range.rolling(
        14, min_periods=14
    ).mean()

    result["atr_pct"] = result["atr_14"] / close

    # RSI
    change = close.diff()
    gains = change.clip(lower=0)
    losses = -change.clip(upper=0)

    average_gain = gains.ewm(
        alpha=1 / 14,
        adjust=False,
        min_periods=14,
    ).mean()

    average_loss = losses.ewm(
        alpha=1 / 14,
        adjust=False,
        min_periods=14,
    ).mean()

    relative_strength = average_gain / average_loss
    rsi = 100 - (100 / (1 + relative_strength))

    rsi = rsi.mask(
        (average_loss == 0) & (average_gain > 0), 100
    )
    rsi = rsi.mask(
        (average_gain == 0) & (average_loss > 0), 0
    )
    rsi = rsi.mask(
        (average_gain == 0) & (average_loss == 0), 50
    )

    result["rsi_14"] = rsi

    # Chart overlays and momentum indicators
    result["sma_20"] = close.rolling(20, min_periods=20).mean()
    result["sma_50"] = close.rolling(50, min_periods=50).mean()

    bb_std = close.rolling(20, min_periods=20).std(ddof=0)
    result["bb_middle"] = result["sma_20"]
    result["bb_upper"] = result["bb_middle"] + 2.0 * bb_std
    result["bb_lower"] = result["bb_middle"] - 2.0 * bb_std

    macd_fast = close.ewm(span=12, adjust=False, min_periods=12).mean()
    macd_slow = close.ewm(span=26, adjust=False, min_periods=26).mean()
    result["macd"] = macd_fast - macd_slow
    result["macd_signal"] = result["macd"].ewm(
        span=9, adjust=False, min_periods=9
    ).mean()
    result["macd_histogram"] = result["macd"] - result["macd_signal"]

    result["support_20"] = low.rolling(20, min_periods=20).min()
    result["resistance_20"] = high.rolling(20, min_periods=20).max()

    # Volume activity. A zero-volume window has a zero activity ratio.
    result["volume_sma_20"] = volume.rolling(
        20, min_periods=20
    ).mean()

    volume_average = result["volume_sma_20"]
    result["volume_ratio_20"] = (
        volume / volume_average
    ).where(volume_average != 0, 0.0)

    # Candle structure
    result["candle_range_pct"] = (high - low) / close
    result["candle_body_pct"] = (close - open_price) / open_price

    upper_wick = high - pd.concat(
        [open_price, close], axis=1
    ).max(axis=1)

    lower_wick = pd.concat(
        [open_price, close], axis=1
    ).min(axis=1) - low

    result["upper_wick_pct"] = upper_wick / close
    result["lower_wick_pct"] = lower_wick / close

    feature_values = result.drop(columns=["timestamp"]).to_numpy(dtype=float)
    if np.isinf(feature_values).any():
        raise ValueError("Feature calculations produced non-finite values")

    return result
