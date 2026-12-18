import numbers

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

    if features.columns.duplicated().any():
        raise ValueError("feature columns must be unique")
    if features.empty:
        raise ValueError("features must contain at least one row")

    required = {"timestamp", "close"}
    missing = required.difference(features.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    if isinstance(horizon, bool) or not isinstance(horizon, numbers.Integral) or horizon < 1:
        raise ValueError("horizon must be a positive integer")
    horizon = int(horizon)

    validated_costs = {}
    for name, value in (
        ("fee_rate", fee_rate),
        ("slippage_rate", slippage_rate),
    ):
        if isinstance(value, (bool, np.bool_)):
            raise ValueError(f"{name} must be a finite non-negative number")
        try:
            numeric_value = float(value)
        except (TypeError, ValueError, OverflowError):
            raise ValueError(f"{name} must be a finite non-negative number") from None
        if not np.isfinite(numeric_value) or numeric_value < 0:
            raise ValueError(f"{name} must be a finite non-negative number")
        validated_costs[name] = numeric_value

    fee_rate = validated_costs["fee_rate"]
    slippage_rate = validated_costs["slippage_rate"]
    threshold = 2.0 * (fee_rate + slippage_rate)
    if threshold >= 1:
        raise ValueError("Round-trip cost threshold must be below 1")

    result = features.copy()

    if result["timestamp"].map(
        lambda value: isinstance(value, (bool, np.bool_))
    ).any():
        raise ValueError("timestamps must be non-negative integers")
    if result["close"].map(
        lambda value: isinstance(value, (bool, np.bool_))
    ).any():
        raise ValueError("close prices must be finite and positive")

    timestamps = pd.to_numeric(result["timestamp"], errors="coerce")
    closes = pd.to_numeric(result["close"], errors="coerce")

    max_int64 = np.iinfo(np.int64).max
    invalid_timestamp = timestamps.isna().any()
    if not invalid_timestamp:
        for value in timestamps.tolist():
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
        raise ValueError("timestamps must be non-negative integers within int64 range")

    if timestamps.duplicated().any() or not timestamps.is_monotonic_increasing:
        raise ValueError("timestamps must be strictly increasing")

    close_values = closes.to_numpy(dtype=float)
    if not np.isfinite(close_values).all() or (close_values <= 0).any():
        raise ValueError("close prices must be finite and positive")

    result["future_close"] = closes.shift(-horizon)
    with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
        result["forward_return"] = result["future_close"] / closes - 1.0
    valid_returns = result["forward_return"].dropna().to_numpy(dtype=float)
    if not np.isfinite(valid_returns).all():
        raise ValueError("forward returns must be finite")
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
