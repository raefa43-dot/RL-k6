import numbers

import numpy as np
import pandas as pd


REQUIRED_FEATURES = [
    "timestamp",
    "ema_spread_10_20",
    "close_to_ema_50",
    "atr_pct",
]


def classify_market(features, window=200, min_periods=60):
    """
    Classify trend and volatility using causal rolling thresholds.

    The current row and historical rows are used only.
    No future observations are used.

    Returns the original features plus:
        trend_threshold
        volatility_low_threshold
        volatility_high_threshold
        trend_regime
        volatility_regime
        trend_strength
        market_regime
    """

    if not isinstance(features, pd.DataFrame) or features.empty:
        raise ValueError("A non-empty feature DataFrame is required")

    if features.columns.has_duplicates:
        raise ValueError("Feature columns must be unique")

    if not features.index.is_unique:
        raise ValueError("Feature index must be unique")

    if (
        not isinstance(window, numbers.Integral)
        or isinstance(window, (bool, np.bool_))
        or window < 2
    ):
        raise ValueError("window must be an integer >= 2")

    if (
        not isinstance(min_periods, numbers.Integral)
        or isinstance(min_periods, (bool, np.bool_))
        or min_periods < 2
        or min_periods > window
    ):
        raise ValueError("Invalid min_periods")

    window = int(window)
    min_periods = int(min_periods)

    missing = set(REQUIRED_FEATURES) - set(features.columns)
    if missing:
        raise ValueError(f"Missing features: {sorted(missing)}")

    for column in REQUIRED_FEATURES:
        if features[column].map(
            lambda value: isinstance(value, (bool, np.bool_))
        ).any():
            raise ValueError(
                f"Boolean values are not valid market regime inputs: {column}"
            )

    result = features.copy()

    timestamps = pd.to_numeric(
        result["timestamp"], errors="coerce"
    )

    timestamp_values = timestamps.to_numpy(dtype=float)
    if not np.isfinite(timestamp_values).all():
        raise ValueError("Invalid timestamps")
    if (timestamp_values < 0).any() or (timestamp_values % 1 != 0).any():
        raise ValueError("Timestamps must be non-negative integers")

    if (timestamps.diff().dropna() <= 0).any():
        raise ValueError("Timestamps must be strictly increasing")

    raw_features = [
        result["ema_spread_10_20"],
        result["close_to_ema_50"],
        result["atr_pct"],
    ]
    converted_features = [
        pd.to_numeric(series, errors="coerce")
        for series in raw_features
    ]
    for raw, converted in zip(raw_features, converted_features):
        if (raw.notna() & converted.isna()).any():
            raise ValueError("Feature values must be numeric or missing")
        if np.isinf(converted.to_numpy(dtype=float)).any():
            raise ValueError("Feature values cannot contain infinity")

    spread, price_position, atr_pct = converted_features

    if (atr_pct.dropna() < 0).any():
        raise ValueError("atr_pct cannot be negative")

    # Adaptive trend threshold from historical trend-strength values.
    trend_threshold = (
        spread.abs()
        .rolling(window=window, min_periods=min_periods)
        .quantile(0.60)
        .clip(lower=0.001)
    )

    # Adaptive volatility thresholds.
    volatility_low = (
        atr_pct
        .rolling(window=window, min_periods=min_periods)
        .quantile(0.25)
    )

    volatility_high = (
        atr_pct
        .rolling(window=window, min_periods=min_periods)
        .quantile(0.75)
    )

    valid_trend = (
        spread.notna()
        & price_position.notna()
        & trend_threshold.notna()
    )

    valid_volatility = (
        atr_pct.notna()
        & volatility_low.notna()
        & volatility_high.notna()
    )

    trend_regime = pd.Series(
        "INSUFFICIENT_DATA", index=result.index, dtype="object"
    )

    trend_regime.loc[
        valid_trend
        & (spread >= trend_threshold)
        & (price_position > 0)
    ] = "UPTREND"

    trend_regime.loc[
        valid_trend
        & (spread <= -trend_threshold)
        & (price_position < 0)
    ] = "DOWNTREND"

    trend_regime.loc[
        valid_trend
        & (trend_regime == "INSUFFICIENT_DATA")
    ] = "RANGE"

    volatility_regime = pd.Series(
        "INSUFFICIENT_DATA", index=result.index, dtype="object"
    )

    volatility_regime.loc[
        valid_volatility & (atr_pct > volatility_high)
    ] = "HIGH"

    volatility_regime.loc[
        valid_volatility & (atr_pct < volatility_low)
    ] = "LOW"

    volatility_regime.loc[
        valid_volatility
        & (volatility_regime == "INSUFFICIENT_DATA")
    ] = "NORMAL"

    # Keep trend and volatility independently available.
    market_regime = pd.Series(
        "INSUFFICIENT_DATA", index=result.index, dtype="object"
    )

    both_valid = valid_trend & valid_volatility

    market_regime.loc[both_valid] = trend_regime.loc[both_valid]

    market_regime.loc[
        both_valid & (volatility_regime == "HIGH")
    ] = "HIGH_VOLATILITY"

    market_regime.loc[
        both_valid & (volatility_regime == "LOW")
    ] = "LOW_VOLATILITY"

    result["trend_threshold"] = trend_threshold
    result["volatility_low_threshold"] = volatility_low
    result["volatility_high_threshold"] = volatility_high
    result["trend_strength"] = spread.abs() / trend_threshold
    result["trend_regime"] = trend_regime
    result["volatility_regime"] = volatility_regime
    result["market_regime"] = market_regime

    return result
