import numbers

import numpy as np
import pandas as pd

from config.markets import SYMBOLS
from data.candle_validator import TIMEFRAME_MS
from config.settings import FORECAST_HORIZON
from config.risk_config import FEE_RATE, SLIPPAGE_RATE
from data.storage import load_candles
from data.candle_time import filter_closed_candles
from engines.features import build_features
from engines.market_regime import classify_market
from engines.forecast_targets import build_forecast_targets


NUMERIC_FEATURES = [
    "return_1",
    "return_5",
    "return_20",
    "volatility_10",
    "volatility_20",
    "close_to_ema_10",
    "close_to_ema_20",
    "close_to_ema_50",
    "ema_spread_10_20",
    "atr_pct",
    "rsi_14",
    "volume_ratio_20",
    "candle_range_pct",
    "candle_body_pct",
    "upper_wick_pct",
    "lower_wick_pct",
    "trend_strength",
]

CATEGORICAL_FEATURES = [
    "trend_regime",
    "volatility_regime",
]

OUTPUT_COLUMNS = [
    "timestamp",
    "symbol",
    "timeframe",
    *NUMERIC_FEATURES,
    *CATEGORICAL_FEATURES,
    "forward_return",
    "target",
]


def build_forecast_dataset(
    timeframe,
    symbols=None,
    horizon=FORECAST_HORIZON,
    fee_rate=FEE_RATE,
    slippage_rate=SLIPPAGE_RATE,
):
    """
    Build a pooled, timestamp-aligned forecast dataset for one timeframe.

    Each symbol is processed independently through the causal feature,
    market-regime, and forecast-target engines.

    Only timestamps with valid rows for every requested symbol are kept.
    Future outcome columns are retained for evaluation, not model inputs.
    """

    if not isinstance(timeframe, str) or not timeframe:
        raise ValueError("A valid timeframe is required")

    if timeframe not in TIMEFRAME_MS:
        raise ValueError(f"Unsupported timeframe: {timeframe}")

    if symbols is None:
        selected_symbols = list(SYMBOLS)
    elif isinstance(symbols, str):
        selected_symbols = [symbols]
    else:
        selected_symbols = list(symbols)

    if not selected_symbols:
        raise ValueError("At least one symbol is required")

    if any(not isinstance(symbol, str) or not symbol.strip() for symbol in selected_symbols):
        raise ValueError("Symbols must be non-empty strings")

    if len(selected_symbols) != len(set(selected_symbols)):
        raise ValueError("Duplicate symbols are not allowed")

    frames = []

    for symbol in selected_symbols:
        candles = load_candles(symbol, timeframe)
        candles = filter_closed_candles(candles, timeframe)

        features = build_features(candles, timeframe)
        regimes = classify_market(features)

        labeled = build_forecast_targets(
            regimes,
            horizon=horizon,
            fee_rate=fee_rate,
            slippage_rate=slippage_rate,
        )

        required = [
            "timestamp",
            *NUMERIC_FEATURES,
            *CATEGORICAL_FEATURES,
            "forward_return",
            "target",
        ]

        if not isinstance(labeled, pd.DataFrame):
            raise TypeError(f"{symbol}: forecast pipeline must return a DataFrame")

        missing = set(required) - set(labeled.columns)
        if missing:
            raise ValueError(
                f"{symbol}: missing dataset columns: {sorted(missing)}"
            )
        if labeled.columns.duplicated().any():
            raise ValueError(f"{symbol}: duplicate dataset columns")

        frame = labeled[required].copy()

        numeric_columns = [
            *NUMERIC_FEATURES,
            "forward_return",
        ]

        for column in numeric_columns:
            frame[column] = pd.to_numeric(
                frame[column], errors="coerce"
            )

        # Warm-up NaNs are expected, but +/- infinity must never enter
        # a persisted training dataset as apparently valid observations.
        frame[numeric_columns] = frame[numeric_columns].replace(
            [np.inf, -np.inf], np.nan
        )

        raw_timestamps = frame["timestamp"]
        if raw_timestamps.map(
            lambda value: isinstance(value, (bool, np.bool_))
        ).any():
            raise ValueError(f"{symbol}: invalid timestamps")

        timestamps = pd.to_numeric(raw_timestamps, errors="coerce")
        max_int64 = np.iinfo(np.int64).max
        invalid_timestamp = timestamps.isna().any()

        # Validate integer timestamps without converting them to float first:
        # float64 cannot distinguish int64 max from 2**63.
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
            raise ValueError(f"{symbol}: invalid timestamps")

        if timestamps.duplicated().any():
            raise ValueError(f"{symbol}: duplicate timestamps")

        if (timestamps.diff().dropna() <= 0).any():
            raise ValueError(f"{symbol}: timestamps are not increasing")

        frame["timestamp"] = timestamps.astype("int64")

        frame = frame.dropna(
            subset=[
                *NUMERIC_FEATURES,
                *CATEGORICAL_FEATURES,
                "forward_return",
                "target",
            ]
        )

        invalid_targets = set(frame["target"].unique()) - {"UP", "DOWN", "NEUTRAL"}
        if invalid_targets:
            raise ValueError(
                f"{symbol}: unsupported forecast targets: {sorted(invalid_targets)}"
            )

        frame = frame[
            ~frame["trend_regime"].isin(["INSUFFICIENT_DATA"])
            & ~frame["volatility_regime"].isin(["INSUFFICIENT_DATA"])
        ].copy()

        if frame.empty:
            raise ValueError(f"{symbol}: no valid forecast rows")

        frame["symbol"] = symbol
        frame["timeframe"] = timeframe

        frames.append(frame)

    common_timestamps = set(frames[0]["timestamp"])

    for frame in frames[1:]:
        common_timestamps.intersection_update(frame["timestamp"])

    if not common_timestamps:
        raise ValueError("Symbols have no common valid timestamps")

    aligned_frames = [
        frame[frame["timestamp"].isin(common_timestamps)].copy()
        for frame in frames
    ]

    result = pd.concat(aligned_frames, ignore_index=True)

    result = result.sort_values(
        ["timestamp", "symbol"]
    ).reset_index(drop=True)

    counts = result.groupby("symbol")["timestamp"].nunique()

    if len(counts) != len(selected_symbols):
        raise ValueError("Not all requested symbols are represented")

    if counts.nunique() != 1:
        raise ValueError("Timestamp alignment failed across symbols")

    if result.duplicated(["symbol", "timestamp"]).any():
        raise ValueError("Duplicate symbol/timestamp rows detected")

    return result[OUTPUT_COLUMNS]
