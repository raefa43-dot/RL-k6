"""Run RL-k6 research engines and publish a machine-readable research snapshot.

This pipeline is research-only. It never submits exchange orders.
"""
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from config.markets import SYMBOLS
from config.settings import FORECAST_HORIZON, REPORTS_DIR, TIMEFRAMES
from data.candle_time import filter_closed_candles
from data.storage import load_candles
from engines.backtester import backtest
from engines.data_splitter import split_forecast_dataset
from engines.forecast_dataset import build_forecast_dataset
from engines.market_regime import classify_market
from engines.market_signal import generate_market_signal
from engines.model_trainer import load_model, train_model
from engines.performance_report import calculate_performance_report
from engines.features import build_features
from engines.timeframe_sync import aggregate_asof

RESEARCH_REPORT = REPORTS_DIR / "research_snapshot.json"
SOURCE_TIMEFRAME = "15m"
SOURCE_TIMEFRAME_MS = 15 * 60 * 1000


def _json_safe(value):
    """Convert NumPy values and non-finite numbers into strict JSON values."""
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, Path):
        return str(value)
    return value


def _forecast_for_symbol(model, feature_columns, symbol, timeframe):
    candles = filter_closed_candles(load_candles(symbol, timeframe), timeframe)
    if candles.empty:
        raise ValueError("No closed candles available for forecast")
    features = build_features(candles, timeframe)
    classified = classify_market(features)
    if classified.empty:
        raise ValueError("No classified rows available for forecast")
    missing = set(feature_columns) - set(classified.columns)
    if missing:
        raise ValueError(f"Missing model features: {sorted(missing)}")
    latest = classified.iloc[[-1]][feature_columns]
    probabilities = model.predict_proba(latest)[0]
    probability_map = {
        str(label): float(probability)
        for label, probability in zip(model.classes_, probabilities)
    }
    predicted = max(probability_map, key=probability_map.get)
    return {
        "symbol": symbol,
        "timestamp": int(classified.iloc[-1]["timestamp"]),
        "prediction": predicted,
        "probabilities": probability_map,
    }


def _run_backtest(symbol, timeframe):
    candles = filter_closed_candles(load_candles(symbol, timeframe), timeframe)
    if candles.empty:
        raise ValueError("No closed candles available for backtest")
    features = build_features(candles, timeframe)
    classified = classify_market(features)
    signaled = generate_market_signal(classified)
    if signaled.empty:
        raise ValueError("No market signals available for backtest")
    result = backtest(signaled, timeframe)
    performance = calculate_performance_report(result["trades"])
    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "status": "ok",
        "summary": {
            key: result[key]
            for key in (
                "final_capital",
                "total_return_pct",
                "trades_count",
                "win_rate_pct",
                "max_drawdown_pct",
            )
        },
        "performance": performance,
    }


def _run_timeframe(timeframe, symbols):
    item = {
        "timeframe": timeframe,
        "status": "ok",
        "engines": {},
        "forecasts": [],
        "backtests": [],
        "synchronization": [],
    }

    try:
        dataset = build_forecast_dataset(timeframe, symbols=symbols)
        split = split_forecast_dataset(dataset, horizon=FORECAST_HORIZON)
        item["engines"]["forecast_dataset"] = {
            "status": "ok",
            "rows": int(len(dataset)),
            "symbols": int(dataset["symbol"].nunique()),
            "timestamps": int(dataset["timestamp"].nunique()),
        }
        item["engines"]["data_splitter"] = {
            "status": "ok",
            "feature_count": len(split["feature_columns"]),
            "target_columns": split["target_columns"],
            "purge_size": split["purge_size"],
            "rows": {
                name: int(len(split[name]["features"]))
                for name in ("train", "validation", "test")
            },
        }
    except Exception as exc:
        dataset = None
        split = None
        item["engines"]["forecast_dataset"] = {
            "status": "error",
            "error": f"{type(exc).__name__}: {exc}",
        }
        item["engines"]["data_splitter"] = {
            "status": "blocked",
            "reason": "Forecast dataset was not built",
        }

    model = None
    if split is not None:
        model_path = Path("storage/models") / f"forecast_model_{timeframe}.pkl"
        report_path = REPORTS_DIR / f"model_trainer_{timeframe}.json"
        try:
            training = train_model(
                split,
                target_column="target",
                model_path=model_path,
                report_path=report_path,
            )
            model = load_model(model_path)
            item["engines"]["model_trainer"] = {
                "status": "ok",
                "report_path": str(report_path),
                "model_path": str(model_path),
                "evaluation": training["evaluation"],
                "training_rows": training["training_rows"],
                "metrics": training["metrics"],
            }
            for symbol in symbols:
                try:
                    item["forecasts"].append(
                        _forecast_for_symbol(
                            model,
                            training["feature_columns"],
                            symbol,
                            timeframe,
                        )
                    )
                except Exception as exc:
                    item["forecasts"].append({
                        "symbol": symbol,
                        "status": "error",
                        "error": f"{type(exc).__name__}: {exc}",
                    })
        except Exception as exc:
            item["engines"]["model_trainer"] = {
                "status": "error",
                "error": f"{type(exc).__name__}: {exc}",
            }
    else:
        item["engines"]["model_trainer"] = {
            "status": "blocked",
            "reason": "Chronological split was not created",
        }

    backtest_errors = 0
    for symbol in symbols:
        try:
            item["backtests"].append(_run_backtest(symbol, timeframe))
        except Exception as exc:
            backtest_errors += 1
            item["backtests"].append({
                "symbol": symbol,
                "timeframe": timeframe,
                "status": "error",
                "error": f"{type(exc).__name__}: {exc}",
            })
    item["engines"]["backtester"] = {
        "status": "ok" if backtest_errors == 0 else (
            "partial" if backtest_errors < len(symbols) else "error"
        ),
        "successful_symbols": len(symbols) - backtest_errors,
        "total_symbols": len(symbols),
    }
    item["engines"]["performance_report"] = {
        "status": item["engines"]["backtester"]["status"],
        "description": "Calculated from simulated backtest trades",
    }

    if timeframe == SOURCE_TIMEFRAME:
        item["engines"]["timeframe_sync"] = {
            "status": "ok",
            "role": "base timeframe",
        }
    else:
        sync_errors = 0
        for symbol in symbols:
            try:
                source = filter_closed_candles(
                    load_candles(symbol, SOURCE_TIMEFRAME),
                    SOURCE_TIMEFRAME,
                )
                if source.empty:
                    raise ValueError("No closed source candles")
                as_of_ms = int(source.iloc[-1]["timestamp"]) + SOURCE_TIMEFRAME_MS
                aggregate = aggregate_asof(
                    source,
                    SOURCE_TIMEFRAME,
                    timeframe,
                    as_of_ms,
                )
                item["synchronization"].append({
                    "symbol": symbol,
                    **aggregate,
                })
            except Exception as exc:
                sync_errors += 1
                item["synchronization"].append({
                    "symbol": symbol,
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}",
                })
        item["engines"]["timeframe_sync"] = {
            "status": "ok" if sync_errors == 0 else (
                "partial" if sync_errors < len(symbols) else "error"
            ),
            "successful_symbols": len(symbols) - sync_errors,
            "total_symbols": len(symbols),
        }

    statuses = [
        engine.get("status")
        for engine in item["engines"].values()
    ]
    if any(status == "error" for status in statuses):
        item["status"] = "partial"
    elif any(status in {"partial", "blocked"} for status in statuses):
        item["status"] = "partial"
    return item


def run_research(symbols=None, timeframes=None, output_path=RESEARCH_REPORT):
    """Run forecast training, signal backtests, reporting and timeframe checks."""
    selected_symbols = list(SYMBOLS if symbols is None else symbols)
    selected_timeframes = list(TIMEFRAMES if timeframes is None else timeframes)
    if not selected_symbols or not selected_timeframes:
        raise ValueError("At least one symbol and timeframe are required")
    if any(timeframe not in TIMEFRAMES for timeframe in selected_timeframes):
        raise ValueError("Unsupported timeframe requested")
    if len(selected_symbols) != len(set(selected_symbols)):
        raise ValueError("Duplicate symbols are not allowed")

    if __import__("config.settings", fromlist=["ENABLE_LIVE_ORDERS"]).ENABLE_LIVE_ORDERS:
        raise RuntimeError("Safety guard: live orders must remain disabled")

    results = [
        _run_timeframe(timeframe, selected_symbols)
        for timeframe in selected_timeframes
    ]
    engine_names = (
        "forecast_dataset",
        "data_splitter",
        "model_trainer",
        "backtester",
        "performance_report",
        "timeframe_sync",
    )
    engine_summary = {}
    for name in engine_names:
        statuses = [item["engines"].get(name, {}).get("status", "missing") for item in results]
        engine_summary[name] = {
            "status": "ok" if all(status == "ok" for status in statuses) else "partial",
            "timeframes_ok": sum(status == "ok" for status in statuses),
            "timeframes_total": len(statuses),
        }

    payload = {
        "project": "RL-k6",
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "ok" if all(item["status"] == "ok" for item in results) else "partial",
        "live_orders": False,
        "paper_trading": False,
        "symbols": selected_symbols,
        "timeframes": selected_timeframes,
        "engine_summary": engine_summary,
        "results": results,
    }
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(_json_safe(payload), ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return payload


def main():
    payload = run_research()
    print(f"Research snapshot written: {RESEARCH_REPORT}")
    print(f"Research status: {payload['status']}")
    for name, result in payload["engine_summary"].items():
        print(
            f"{name}: {result['timeframes_ok']}/"
            f"{result['timeframes_total']} timeframes"
        )


if __name__ == "__main__":
    main()
