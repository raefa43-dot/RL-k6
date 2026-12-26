"""Generate static forecast snapshots for GitHub Pages from trained RL-K6 models."""
import json
from datetime import datetime, timezone
from pathlib import Path

from config.markets import SYMBOLS
from config.settings import FORECAST_HORIZON, PROJECT_ROOT, TIMEFRAMES
from data.storage import load_candles
from data.candle_time import filter_closed_candles
from engines.features import build_features
from engines.market_regime import classify_market
from engines.model_trainer import load_model

OUTPUT = PROJECT_ROOT / "public" / "forecast_snapshot.json"


def generate():
    generated_at = datetime.now(timezone.utc).isoformat()
    snapshot = {
        "project": "RL-k6",
        "model_quality": {},
        "status": "ok",
        "generated_at": generated_at,
        "live_orders": False,
        "paper_trading": False,
        "horizon": FORECAST_HORIZON,
        "horizon_unit": "candles",
        "timeframes": {},
        "errors": [],
    }

    for timeframe in TIMEFRAMES:
        model_path = PROJECT_ROOT / "storage" / "models" / f"forecast_model_{timeframe}.pkl"
        model = load_model(model_path)
        report_path = PROJECT_ROOT / "reports" / f"forecast_model_{timeframe}.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        metrics = report.get("metrics", {})
        calibration = report.get("calibration", {})
        calibration_status = str(calibration.get("status", "not_available"))
        confidence_type = (
            "temperature_scaled_class_probability"
            if calibration_status == "fitted"
            else "uncalibrated_class_probability"
        )
        snapshot["model_quality"][timeframe] = {
            "calibration": {
                "status": calibration_status,
                "method": calibration.get("method"),
                "temperature": calibration.get("temperature", 1.0),
                "validation_rows": calibration.get("validation_rows"),
            },
            "evaluation": report.get("evaluation"),
            "training_rows": report.get("training_rows"),
            "test_rows": metrics.get("rows"),
            "accuracy": metrics.get("accuracy"),
            "log_loss": metrics.get("log_loss"),
            "brier_score": metrics.get("brier_score"),
            "generated_at": generated_at,
        }
        frame_result = {"generated_at": generated_at, "symbols": {}}
        required = list(model.feature_columns_)

        for symbol in SYMBOLS:
            try:
                candles = filter_closed_candles(load_candles(symbol, timeframe), timeframe).tail(1000)
                if candles.empty:
                    raise ValueError("لا توجد شموع مغلقة")
                regimes = classify_market(build_features(candles, timeframe))
                latest = regimes.iloc[-1]
                if latest["trend_regime"] == "INSUFFICIENT_DATA" or latest["volatility_regime"] == "INSUFFICIENT_DATA":
                    raise ValueError("بيانات تاريخية غير كافية")
                missing = set(required) - set(regimes.columns)
                if missing:
                    raise ValueError(f"أعمدة النموذج غير متاحة: {sorted(missing)}")
                probabilities = model.predict_proba(regimes.iloc[[-1]][required])[0]
                probability_map = {str(k): float(v) for k, v in zip(model.classes_, probabilities)}
                if not probability_map or any(not (0 <= v <= 1) for v in probability_map.values()):
                    raise ValueError("احتمالات النموذج غير صالحة")
                forecast = max(probability_map, key=probability_map.get)
                frame_result["symbols"][symbol] = {
                    "status": "ok",
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "timestamp": int(latest["timestamp"]),
                    "forecast": forecast,
                    "confidence": probability_map[forecast],
                    "confidence_type": confidence_type,
                    "probabilities": probability_map,
                }
            except Exception as exc:
                snapshot["errors"].append({"symbol": symbol, "timeframe": timeframe, "message": str(exc)})
                frame_result["symbols"][symbol] = {
                    "status": "error",
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "message": str(exc),
                }
        snapshot["timeframes"][timeframe] = frame_result

    total = len(SYMBOLS) * len(TIMEFRAMES)
    succeeded = sum(
        1 for frame in snapshot["timeframes"].values()
        for item in frame["symbols"].values() if item["status"] == "ok"
    )
    snapshot["summary"] = {"total": total, "succeeded": succeeded, "failed": total - succeeded}
    if succeeded == 0:
        raise RuntimeError("No forecast was generated")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(snapshot["summary"], ensure_ascii=False))
    if succeeded != total:
        raise RuntimeError(f"Only {succeeded}/{total} forecasts generated")


if __name__ == "__main__":
    generate()
