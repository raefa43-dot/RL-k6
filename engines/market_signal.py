import numpy as np
import pandas as pd

REQUIRED_COLUMNS = [
    "timestamp", "ema_spread_10_20", "close_to_ema_50", "atr_pct",
    "return_5", "return_20", "rsi_14", "volume_ratio_20",
    "candle_body_pct", "trend_regime", "volatility_regime",
]
NUMERIC_COLUMNS = [
    "ema_spread_10_20", "close_to_ema_50", "atr_pct", "return_5",
    "return_20", "rsi_14", "volume_ratio_20", "candle_body_pct",
]
SIGNAL_THRESHOLD = 0.12

def generate_market_signal(features):
    """Generate a causal research-only directional reading, not a trade instruction."""
    if not isinstance(features, pd.DataFrame) or features.empty:
        raise ValueError("A non-empty feature DataFrame is required")
    if features.columns.has_duplicates:
        raise ValueError("Feature columns must be unique")
    if not features.index.is_unique:
        raise ValueError("Feature index must be unique")
    missing = set(REQUIRED_COLUMNS) - set(features.columns)
    if missing:
        raise ValueError(f"Missing features: {sorted(missing)}")
    result = features.copy()
    boolean_columns = ["timestamp", *NUMERIC_COLUMNS]
    for column in boolean_columns:
        if result[column].map(
            lambda value: isinstance(value, (bool, np.bool_))
        ).any():
            raise ValueError(f"Boolean values are not valid market signal inputs: {column}")
    timestamps = pd.to_numeric(result["timestamp"], errors="coerce")
    if not np.isfinite(timestamps.to_numpy(dtype=float)).all():
        raise ValueError("Timestamps must be finite numeric values")
    if (timestamps.diff().dropna() <= 0).any():
        raise ValueError("Timestamps must be strictly increasing")
    numeric = {}
    for column in NUMERIC_COLUMNS:
        values = pd.to_numeric(result[column], errors="coerce")
        if np.isinf(values.to_numpy(dtype=float)).any():
            raise ValueError(f"{column} cannot contain infinity")
        numeric[column] = values
    atr = numeric["atr_pct"]
    valid = atr.notna() & (atr > 0)
    for column in NUMERIC_COLUMNS:
        if column != "atr_pct":
            valid &= numeric[column].notna()
    valid &= result["trend_regime"].isin(["UPTREND", "DOWNTREND", "RANGE"])
    valid &= result["volatility_regime"].isin(["LOW", "NORMAL", "HIGH"])
    score = pd.Series(np.nan, index=result.index, dtype=float)
    strength = pd.Series("UNAVAILABLE", index=result.index, dtype="object")
    signal = pd.Series("INSUFFICIENT_DATA", index=result.index, dtype="object")
    reasons = pd.Series([["WARMUP_OR_MISSING_FEATURES"] for _ in range(len(result))],
                        index=result.index, dtype="object")
    if valid.any():
        safe_atr = atr.loc[valid]
        ema_component = np.tanh(numeric["ema_spread_10_20"].loc[valid] / (safe_atr * np.sqrt(10.0)))
        position_component = np.tanh(numeric["close_to_ema_50"].loc[valid] / (safe_atr * np.sqrt(50.0)))
        trend_component = 0.65 * ema_component + 0.35 * position_component
        return_5_component = np.tanh(numeric["return_5"].loc[valid] / (safe_atr * np.sqrt(5.0)))
        return_20_component = np.tanh(numeric["return_20"].loc[valid] / (safe_atr * np.sqrt(20.0)))
        momentum_component = 0.55 * return_5_component + 0.45 * return_20_component
        rsi_component = ((numeric["rsi_14"].loc[valid] - 50.0) / 25.0).clip(-1.0, 1.0)
        candle_component = np.tanh(numeric["candle_body_pct"].loc[valid] / safe_atr)
        raw_score = (0.35 * trend_component + 0.30 * momentum_component
                     + 0.20 * rsi_component + 0.15 * candle_component)
        volume = numeric["volume_ratio_20"].loc[valid].clip(lower=0.0)
        volume_factor = (0.85 + 0.15 * np.log1p(volume)).clip(lower=0.85, upper=1.15)
        trend_regime = result.loc[valid, "trend_regime"]
        volatility_regime = result.loc[valid, "volatility_regime"]
        regime_factor = pd.Series(1.0, index=raw_score.index)
        regime_factor.loc[trend_regime == "RANGE"] *= 0.85
        regime_factor.loc[volatility_regime == "HIGH"] *= 0.85
        regime_factor.loc[volatility_regime == "LOW"] *= 0.95
        final_score = (raw_score * volume_factor * regime_factor).clip(-1.0, 1.0)
        score.loc[valid] = final_score
        signal.loc[valid & (score >= SIGNAL_THRESHOLD)] = "BULLISH"
        signal.loc[valid & (score <= -SIGNAL_THRESHOLD)] = "BEARISH"
        signal.loc[valid & (score.abs() < SIGNAL_THRESHOLD)] = "NEUTRAL"
        magnitude = score.loc[valid].abs()
        strength.loc[valid & (magnitude < 0.30)] = "WEAK"
        strength.loc[valid & (magnitude >= 0.30) & (magnitude < 0.60)] = "MODERATE"
        strength.loc[valid & (magnitude >= 0.60)] = "STRONG"
        for index in result.index[valid]:
            row_reasons = []
            row_score = float(score.loc[index])
            if trend_regime.loc[index] == "UPTREND":
                row_reasons.append("UPTREND_REGIME")
            elif trend_regime.loc[index] == "DOWNTREND":
                row_reasons.append("DOWNTREND_REGIME")
            else:
                row_reasons.append("RANGE_REGIME")
            if momentum_component.loc[index] >= 0.10:
                row_reasons.append("POSITIVE_MOMENTUM")
            elif momentum_component.loc[index] <= -0.10:
                row_reasons.append("NEGATIVE_MOMENTUM")
            if numeric["rsi_14"].loc[index] >= 55:
                row_reasons.append("RSI_BULLISH")
            elif numeric["rsi_14"].loc[index] <= 45:
                row_reasons.append("RSI_BEARISH")
            if numeric["volume_ratio_20"].loc[index] >= 1.20:
                row_reasons.append("ABOVE_AVERAGE_VOLUME")
            if volatility_regime.loc[index] == "HIGH":
                row_reasons.append("HIGH_VOLATILITY")
            elif volatility_regime.loc[index] == "LOW":
                row_reasons.append("LOW_VOLATILITY")
            if abs(row_score) < SIGNAL_THRESHOLD:
                row_reasons.append("NO_CLEAR_DIRECTIONAL_EDGE")
            reasons.loc[index] = row_reasons
    result["signal_status"] = np.where(valid, "OK", "INSUFFICIENT_DATA")
    result["market_signal"] = signal
    result["signal_score"] = score
    result["signal_strength"] = strength
    result["signal_reasons"] = reasons
    return result



def attach_forecast_predictions(features, model, min_confidence=0.55):
    """Attach validated ML forecasts to market features without creating orders."""
    from engines.forecast_inference import predict_forecast

    if not isinstance(features, pd.DataFrame) or features.empty:
        raise ValueError("A non-empty feature DataFrame is required")
    columns = getattr(model, "feature_columns_", None)
    if not isinstance(columns, (list, tuple)) or not columns:
        raise ValueError("Forecast model has no fitted feature schema")
    missing = set(columns) - set(features.columns)
    if missing:
        raise ValueError(f"Forecast model features are missing: {sorted(missing)}")

    model_features = features.loc[:, list(columns)]
    metadata = features.loc[:, ["timestamp"]]
    predictions = predict_forecast(
        model, model_features, metadata=metadata,
        min_confidence=min_confidence,
    )
    if not predictions.index.equals(features.index):
        raise ValueError("Forecast predictions are not aligned with market features")
    if len(predictions) != len(features):
        raise ValueError("Forecast prediction row count does not match market features")

    result = features.copy()
    for column in predictions.columns:
        if column == "timestamp":
            continue
        if column in result.columns:
            raise ValueError(f"Forecast output would overwrite market feature: {column}")
        result[column] = predictions[column]
    return result

def analyze_market(candles, timeframe, now_ms=None, include_backtest=True,
                   forecast_model=None, forecast_min_confidence=0.55):
    """Run closed-candle analysis through signal generation and simulation.

    Data flow: OHLCV -> features -> regime -> directional signal -> backtest
    -> performance report. Research only; no order is ever submitted.
    """
    from data.candle_time import filter_closed_candles
    from engines.features import build_features
    from engines.market_regime import classify_market

    closed = filter_closed_candles(candles, timeframe, now_ms=now_ms)
    if closed.empty:
        raise ValueError("No closed candles available for market analysis")

    features = build_features(closed, timeframe)
    regimes = classify_market(features)
    signals = generate_market_signal(regimes)
    enriched = regimes.merge(
        signals[["timestamp", "market_signal", "signal_score",
                 "signal_strength", "signal_status", "signal_reasons"]],
        on="timestamp",
        how="inner",
        validate="one_to_one",
    )
    if len(enriched) != len(closed):
        raise ValueError("Signal alignment failed against closed OHLCV candles")

    forecast_predictions = None
    if forecast_model is not None:
        forecast_predictions = attach_forecast_predictions(
            features, forecast_model, min_confidence=forecast_min_confidence
        )
        forecast_columns = [
            column for column in forecast_predictions.columns
            if column not in features.columns
        ]
        enriched = enriched.merge(
            forecast_predictions[["timestamp", *forecast_columns]],
            on="timestamp",
            how="inner",
            validate="one_to_one",
        )
        if len(enriched) != len(closed):
            raise ValueError("Forecast alignment failed against closed OHLCV candles")

    result = {
        "candles": closed,
        "features": features,
        "regimes": regimes,
        "signals": signals,
        "enriched": enriched,
        "forecasts": forecast_predictions,
        "forecast_status": "ok" if forecast_predictions is not None else "not_requested",
        "backtest": None,
        "performance": None,
        "backtest_status": "not_requested",
    }
    if include_backtest:
        from engines.backtester import backtest
        from engines.performance_report import calculate_performance_report

        simulation = backtest(
            enriched, timeframe, now_ms=now_ms, signal_column="market_signal"
        )
        report = calculate_performance_report(simulation["trades"])
        result["backtest"] = simulation
        result["performance"] = report
        result["backtest_status"] = "ok"
    return result
