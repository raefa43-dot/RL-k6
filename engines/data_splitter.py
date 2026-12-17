"""Chronological dataset splitting with a horizon-sized label isolation gap."""

import numpy as np
import pandas as pd
from config.settings import FORECAST_HORIZON

METADATA_COLUMNS = {"timestamp", "symbol", "timeframe"}
DEFAULT_TARGET_COLUMNS = {"target", "forward_return", "future_close", "target_threshold"}

def split_forecast_dataset(dataset, horizon=FORECAST_HORIZON, train_size=0.70,
                           validation_size=0.15, test_size=0.15,
                           timestamp_column="timestamp", target_columns=None):
    """Split pooled forecast rows chronologically with a purging gap."""
    if not isinstance(dataset, pd.DataFrame):
        raise TypeError("dataset must be a pandas DataFrame")
    if dataset.empty:
        raise ValueError("dataset must not be empty")
    if timestamp_column not in dataset.columns:
        raise ValueError(f"Missing timestamp column: {timestamp_column}")
    if isinstance(horizon, bool) or not isinstance(horizon, int) or horizon < 1:
        raise ValueError("horizon must be a positive integer")
    ratios = (train_size, validation_size, test_size)
    if any(not isinstance(value, (int, float)) or not np.isfinite(value) or value <= 0 for value in ratios):
        raise ValueError("split sizes must be finite positive numbers")
    if not np.isclose(sum(ratios), 1.0):
        raise ValueError("train_size, validation_size and test_size must sum to 1")
    frame = dataset.copy()
    timestamps = pd.to_numeric(frame[timestamp_column], errors="coerce")
    if timestamps.isna().any() or not np.isfinite(timestamps.to_numpy(dtype=float)).all():
        raise ValueError("timestamps must be finite numeric values")
    frame[timestamp_column] = timestamps
    ordered_times = np.sort(frame[timestamp_column].unique())
    if len(ordered_times) <= 2 * horizon + 2:
        raise ValueError("not enough unique timestamps for purged chronological splits")
    if target_columns is None:
        targets = [column for column in frame.columns if column in DEFAULT_TARGET_COLUMNS or column.startswith("target_")]
    else:
        targets = list(target_columns)
        missing = set(targets).difference(frame.columns)
        if missing:
            raise ValueError(f"Missing target columns: {sorted(missing)}")
    if not targets:
        raise ValueError("No target columns found; provide target_columns explicitly")
    n_times = len(ordered_times)
    first_boundary = int(n_times * train_size)
    second_boundary = int(n_times * (train_size + validation_size))
    if first_boundary <= horizon or second_boundary - first_boundary <= horizon:
        raise ValueError("split sizes leave too few timestamps after purging")
    segments = {
        "train": ordered_times[:first_boundary - horizon],
        "validation": ordered_times[first_boundary:second_boundary - horizon],
        "test": ordered_times[second_boundary:],
    }
    leakage_columns = {
        column for column in frame.columns
        if column in DEFAULT_TARGET_COLUMNS or column.startswith("target_")
        or column.startswith("future_") or column.startswith("forward_")
    }
    feature_columns = [column for column in frame.columns
                       if column not in set(targets) | METADATA_COLUMNS | leakage_columns]
    if not feature_columns:
        raise ValueError("No feature columns remain after separating metadata and targets")
    result = {}
    for name, times in segments.items():
        part = frame[frame[timestamp_column].isin(times)].copy()
        if part.empty:
            raise ValueError(f"{name} split is empty after purging")
        result[name] = {"features": part[feature_columns].copy(),
                        "targets": part[targets].copy(), "data": part}
    result["feature_columns"] = feature_columns
    result["target_columns"] = targets
    result["purge_size"] = horizon
    result["purged_timestamps"] = {
        "train_validation": ordered_times[first_boundary - horizon:first_boundary].tolist(),
        "validation_test": ordered_times[second_boundary - horizon:second_boundary].tolist(),
    }
    return result
