import numpy as np
import pandas as pd

from config.settings import FORECAST_HORIZON
from config.risk_config import FEE_RATE, SLIPPAGE_RATE


def build_forecast_targets(
    features,
    horizon=FORECAST_HORIZON,
    fee_rate=FEE_RATE,
    slippage_rate=SLIPPAGE_RATE,
):
    """Create future outcome labels without changing input features."""
    if not isinstance(features, pd.DataFrame):
        raise TypeError("features must be a pandas DataFrame")

    required = {"timestamp", "close"}
    missing = required.difference(features.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    if isinstance(horizon, bool) or not isinstance(horizon, int) or horizon < 1:
        raise ValueError("horizon must be a positive integer")

    for name, value in (
        ("fee_rate", fee_rate),
        ("slippage_rate", slippage_rate),
    ):
        if not np.isfinite(value) or value < 0:
            raise ValueError(f"{name} must be finite and non-negative")

    threshold = 2.0 * (float(fee_rate) + float(slippage_rate))
    if threshold >= 1:
        raise ValueError("Round-trip cost threshold must be below 1")

    result = features.copy()

    timestamps = pd.to_numeric(result["timestamp"], errors="coerce")
    closes = pd.to_numeric(result["close"], errors="coerce")

    if not np.isfinite(timestamps.to_numpy(dtype=float)).all():
        raise ValueError("timestamps must be finite numeric values")

    if timestamps.duplicated().any() or not timestamps.is_monotonic_increasing:
        raise ValueError("timestamps must be strictly increasing")

    close_values = closes.to_numpy(dtype=float)
    if not np.isfinite(close_values).all() or (close_values <= 0).any():
        raise ValueError("close prices must be finite and positive")

    result["future_close"] = closes.shift(-horizon)
    result["forward_return"] = result["future_close"] / closes - 1.0
    result["target_threshold"] = threshold

    targets = pd.Series(pd.NA, index=result.index, dtype="object")
    valid = result["forward_return"].notna()

    targets.loc[valid & (result["forward_return"] > threshold)] = "UP"
    targets.loc[valid & (result["forward_return"] < -threshold)] = "DOWN"
    targets.loc[
        valid
        & (result["forward_return"] >= -threshold)
        & (result["forward_return"] <= threshold)
    ] = "NEUTRAL"

    result["target"] = targets
    return result
