from datetime import datetime, timezone
from pathlib import Path
import math

import pandas as pd
from flask import Flask, render_template, jsonify, request, send_file

from config.markets import SYMBOLS
from config.settings import TIMEFRAMES, PROJECT_ROOT, FORECAST_HORIZON
from data.storage import load_candles
from data.candle_time import filter_closed_candles
from engines.features import build_features
from engines.market_regime import classify_market
from engines.market_signal import generate_market_signal
from engines.model_trainer import load_model
from engines.forecast_dataset import NUMERIC_FEATURES, CATEGORICAL_FEATURES


app = Flask(__name__)


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/research")
@app.get("/research.html")
def research():
    return render_template("research.html")


@app.get("/gauge-btc.png")
def gauge_btc_image():
    image_path = Path(__file__).resolve().parent.parent / "gauge-btc.png"
    return send_file(image_path, mimetype="image/png")


@app.get("/gauge-fg.png")
def gauge_fg_image():
    image_path = Path(__file__).resolve().parent.parent / "gauge-fg.png"
    return send_file(image_path, mimetype="image/png")


@app.get("/health")
def health():
    return jsonify({
        "project": "RL-k6",
        "status": "ok",
        "live_orders": False,
        "paper_trading": False,
    })


@app.get("/api/candles")
def candles_api():
    """Serve validated, closed OHLCV candles from RL-K6 local storage."""
    symbol = request.args.get("symbol", "BTC/USDT")
    timeframe = request.args.get("timeframe", "15m")

    if symbol not in SYMBOLS:
        return jsonify({
            "status": "error",
            "message": "زوج التداول غير مدعوم",
            "allowed_symbols": SYMBOLS,
        }), 400

    if timeframe not in TIMEFRAMES:
        return jsonify({
            "status": "error",
            "message": "الفاصل الزمني غير مدعوم",
            "allowed_timeframes": TIMEFRAMES,
        }), 400

    try:
        limit = int(request.args.get("limit", "500"))
    except (TypeError, ValueError):
        return jsonify({"status": "error", "message": "قيمة limit غير صالحة"}), 400

    if not 1 <= limit <= 500:
        return jsonify({"status": "error", "message": "limit يجب أن يكون بين 1 و500"}), 400

    try:
        candles = load_candles(symbol, timeframe)
        candles = filter_closed_candles(candles, timeframe).tail(limit)
        if candles.empty:
            return jsonify({"status": "error", "message": "لا توجد شموع مغلقة متاحة"}), 503

        rows = []
        for row in candles.itertuples(index=False):
            rows.append({
                "timestamp": int(row.timestamp),
                "open": float(row.open),
                "high": float(row.high),
                "low": float(row.low),
                "close": float(row.close),
                "volume": float(row.volume),
            })

        return jsonify({
            "project": "RL-k6",
            "status": "ok",
            "source": "local_storage",
            "symbol": symbol,
            "timeframe": timeframe,
            "count": len(rows),
            "candles": rows,
            "live_orders": False,
            "paper_trading": False,
        })
    except FileNotFoundError as exc:
        return jsonify({"status": "error", "message": str(exc)}), 503
    except Exception as exc:
        app.logger.exception("Failed to serve stored candles")
        return jsonify({"status": "error", "message": str(exc)}), 500


@app.get("/api/quant")
def quant_api():
    """Return real quantitative engine outputs for the latest closed candle."""
    symbol = request.args.get("symbol", "BTC/USDT")
    timeframe = request.args.get("timeframe", "15m")

    if symbol not in SYMBOLS:
        return jsonify({
            "status": "error",
            "message": "زوج التداول غير مدعوم",
            "allowed_symbols": SYMBOLS,
        }), 400

    if timeframe not in TIMEFRAMES:
        return jsonify({
            "status": "error",
            "message": "الفاصل الزمني غير مدعوم",
            "allowed_timeframes": TIMEFRAMES,
        }), 400

    try:
        candles = load_candles(symbol, timeframe)
        candles = filter_closed_candles(candles, timeframe).tail(500)
        if candles.empty:
            return jsonify({
                "status": "error",
                "message": "لا توجد شموع مغلقة متاحة للتحليل",
            }), 503

        features = build_features(candles, timeframe)
        regimes = classify_market(features)
        signals = generate_market_signal(regimes)
        last = signals.iloc[-1]

        def number(column):
            value = last[column]
            if pd.isna(value):
                return None
            value = float(value)
            return value if math.isfinite(value) else None

        signal_status = str(last["signal_status"])
        reasons = last["signal_reasons"]
        if not isinstance(reasons, list):
            reasons = []

        return jsonify({
            "project": "RL-k6",
            "status": "ok" if signal_status == "OK" else "insufficient_data",
            "source": "local_storage",
            "symbol": symbol,
            "timeframe": timeframe,
            "timestamp": int(last["timestamp"]),
            "rsi": number("rsi_14"),
            "macd": number("macd"),
            "macd_signal": number("macd_signal"),
            "macd_histogram": number("macd_histogram"),
            "ema": number("ema_20"),
            "sma": number("sma_20"),
            "atr": number("atr_14"),
            "atr_pct": number("atr_pct"),
            "volatility": number("volatility_20"),
            "trend": str(last["trend_regime"]),
            "volatility_regime": str(last["volatility_regime"]),
            "regime": str(last["market_regime"]),
            "signal_status": signal_status,
            "signal": str(last["market_signal"]),
            "signal_score": number("signal_score"),
            "signal_strength": str(last["signal_strength"]),
            "signal_reasons": reasons,
            "live_orders": False,
            "paper_trading": False,
        })
    except FileNotFoundError as exc:
        return jsonify({"status": "error", "message": str(exc)}), 503
    except ValueError as exc:
        return jsonify({"status": "error", "message": str(exc)}), 422
    except Exception as exc:
        app.logger.exception("Failed to calculate quantitative analysis")
        return jsonify({"status": "error", "message": str(exc)}), 500


@app.get("/api/forecast")
def forecast_api():
    """Return the latest model forecast and its raw class probability."""
    symbol = request.args.get("symbol", "BTC/USDT")
    timeframe = request.args.get("timeframe", "15m")

    if symbol not in SYMBOLS:
        return jsonify({"status": "error", "message": "زوج التداول غير مدعوم"}), 400
    if timeframe not in TIMEFRAMES:
        return jsonify({"status": "error", "message": "الفاصل الزمني غير مدعوم"}), 400

    try:
        candles = filter_closed_candles(
            load_candles(symbol, timeframe), timeframe
        ).tail(1000)
        if candles.empty:
            return jsonify({"status": "error", "message": "لا توجد شموع مغلقة"}), 503

        features = build_features(candles, timeframe)
        regimes = classify_market(features)
        latest = regimes.iloc[-1]

        if (
            latest["trend_regime"] == "INSUFFICIENT_DATA"
            or latest["volatility_regime"] == "INSUFFICIENT_DATA"
        ):
            return jsonify({
                "project": "RL-k6",
                "status": "insufficient_data",
                "forecast": None,
                "confidence": None,
                "message": "بيانات تاريخية غير كافية للتنبؤ",
                "horizon": FORECAST_HORIZON,
                "live_orders": False,
                "paper_trading": False,
            })

        model_path = (
            PROJECT_ROOT / "storage" / "models"
            / f"forecast_model_{timeframe}.pkl"
        )
        model = load_model(model_path)
        required = list(model.feature_columns_)
        missing = set(required) - set(regimes.columns)
        if missing:
            raise ValueError(
                f"Model feature columns are unavailable: {sorted(missing)}"
            )

        model_input = regimes.iloc[[-1]][required]
        probabilities = model.predict_proba(model_input)[0]
        calibration_status = "not_available"
        calibration_method = None
        calibration_temperature = float(getattr(model, "temperature_", 1.0))
        calibration_report_path = (
            PROJECT_ROOT / "reports" / f"forecast_model_{timeframe}.json"
        )
        if calibration_report_path.is_file():
            try:
                calibration_report = __import__("json").loads(
                    calibration_report_path.read_text(encoding="utf-8")
                )
                calibration = calibration_report.get("calibration", {})
                calibration_status = str(calibration.get("status", "not_available"))
                calibration_method = calibration.get("method")
                calibration_temperature = calibration.get(
                    "temperature", calibration_temperature
                )
            except (OSError, ValueError, TypeError):
                calibration_status = "not_available"
        confidence_type = (
            "temperature_scaled_class_probability"
            if calibration_status == "fitted"
            else "uncalibrated_class_probability"
        )
        classes = list(model.classes_)
        if len(classes) != len(probabilities) or not classes:
            raise ValueError("Model returned an invalid probability vector")

        probability_map = {
            str(label): float(probability)
            for label, probability in zip(classes, probabilities)
        }
        values = list(probability_map.values())
        if (
            not all(math.isfinite(value) and 0 <= value <= 1 for value in values)
            or not math.isclose(sum(values), 1.0, rel_tol=1e-5, abs_tol=1e-6)
        ):
            raise ValueError("Model probabilities are invalid")

        forecast = max(probability_map, key=probability_map.get)
        confidence = probability_map[forecast]
        return jsonify({
            "project": "RL-k6",
            "status": "ok",
            "source": "trained_model",
            "symbol": symbol,
            "timeframe": timeframe,
            "timestamp": int(latest["timestamp"]),
            "forecast": forecast,
            "confidence": confidence,
            "confidence_type": confidence_type,
            "calibration": {
                "status": calibration_status,
                "method": calibration_method,
                "temperature": calibration_temperature,
            },
            "probabilities": probability_map,
            "horizon": FORECAST_HORIZON,
            "horizon_unit": "candles",
            "live_orders": False,
            "paper_trading": False,
        })
    except FileNotFoundError:
        return jsonify({
            "project": "RL-k6",
            "status": "model_not_trained",
            "message": (
                "لا يوجد نموذج مدرّب لهذا الفاصل. شغّل "
                f"python -m engines.train_forecast --timeframe {timeframe}"
            ),
            "forecast": None,
            "confidence": None,
            "live_orders": False,
            "paper_trading": False,
        }), 503
    except ValueError as exc:
        return jsonify({"status": "error", "message": str(exc)}), 422
    except Exception as exc:
        app.logger.exception("Failed to calculate forecast")
        return jsonify({"status": "error", "message": str(exc)}), 500


@app.get("/api/market")
def market_api():
    timeframe = request.args.get("timeframe", "15m")

    if timeframe not in TIMEFRAMES:
        return jsonify({
            "status": "error",
            "message": "الفاصل الزمني غير مدعوم",
            "allowed_timeframes": TIMEFRAMES,
        }), 400

    durations_ms = {
        "15m": 15 * 60 * 1000,
        "30m": 30 * 60 * 1000,
        "1h": 60 * 60 * 1000,
        "4h": 4 * 60 * 60 * 1000,
    }

    results = []

    for symbol in SYMBOLS:
        try:
            candles = load_candles(symbol, timeframe)
            candles = filter_closed_candles(candles, timeframe)
            features = build_features(candles, timeframe)
            regimes = classify_market(features)

            if regimes.empty:
                raise ValueError("لا توجد نتائج كافية لتصنيف السوق")

            last = regimes.iloc[-1]

            timestamp = int(last["timestamp"])
            candle_close_timestamp = (
                timestamp + durations_ms[timeframe]
            )

            results.append({
                "symbol": symbol,
                "timeframe": timeframe,
                "timestamp": timestamp,
                "candle_close_time": datetime.fromtimestamp(
                    candle_close_timestamp / 1000,
                    tz=timezone.utc
                ).isoformat(),
                "close": float(last["close"]),
                "market_regime": str(last["market_regime"]),
                "trend_regime": str(last["trend_regime"]),
                "volatility_regime": str(last["volatility_regime"]),
                "trend_strength": float(last["trend_strength"]),
                "rsi_14": float(last["rsi_14"]),
                "atr_pct": float(last["atr_pct"]),
            })

        except Exception as exc:
            results.append({
                "symbol": symbol,
                "timeframe": timeframe,
                "status": "error",
                "message": str(exc),
            })

    success_count = sum(
        1 for item in results if "market_regime" in item
    )

    return jsonify({
        "project": "RL-k6",
        "status": "ok" if success_count == len(SYMBOLS) else "partial",
        "source": "local_storage",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "timeframe": timeframe,
        "live_orders": False,
        "paper_trading": False,
        "total_symbols": len(SYMBOLS),
        "successful_symbols": success_count,
        "results": results,
    })


@app.get("/api/gauges")
def gauges_api():
    """Return market gauges calculated from closed stored candles only."""
    symbol = request.args.get("symbol", "BTC/USDT")
    timeframe = request.args.get("timeframe", "15m")
    if symbol not in SYMBOLS:
        return jsonify({"project": "RL-k6", "status": "error",
                        "message": "زوج التداول غير مدعوم",
                        "allowed_symbols": SYMBOLS}), 400
    if timeframe not in TIMEFRAMES:
        return jsonify({"project": "RL-k6", "status": "error",
                        "message": "الفاصل الزمني غير مدعوم",
                        "allowed_timeframes": TIMEFRAMES}), 400

    def read_market(pair):
        candles = filter_closed_candles(load_candles(pair, timeframe), timeframe)
        if candles.empty:
            raise FileNotFoundError(f"No closed candles for {pair}")
        features = build_features(candles.tail(500), timeframe)
        regimes = classify_market(features)
        if regimes.empty:
            raise ValueError(f"Insufficient market data for {pair}")
        latest = regimes.iloc[-1]
        close = float(latest["close"])
        previous = float(regimes.iloc[-21]["close"]) if len(regimes) >= 21 else None
        change = ((close / previous) - 1.0) * 100 if previous and previous > 0 else None
        trend = str(latest["trend_regime"])
        strength = float(latest["trend_strength"]) if pd.notna(latest["trend_strength"]) else None
        return {"close": close, "change": change, "trend": trend,
                "strength": strength, "timestamp": int(latest["timestamp"])}

    try:
        selected = read_market(symbol)
        btc = selected if symbol == "BTC/USDT" else read_market("BTC/USDT")
        if selected["change"] is None or btc["change"] is None:
            relative = None
        else:
            relative = selected["change"] - btc["change"]

        def pct(value):
            return None if value is None else f"{value:+.2f}%"

        def trend_label(value):
            return {"UPTREND": "صاعد", "DOWNTREND": "هابط",
                    "RANGE": "عرضي"}.get(value, "بيانات غير كافية")

        def strength_label(value):
            if value is None:
                return "غير متاح"
            if value >= 1.5:
                return "قوي"
            if value >= 1.0:
                return "متوسط"
            return "ضعيف"

        btc_label = trend_label(btc["trend"])
        selected_label = trend_label(selected["trend"])
        relative_label = ("يتفوق على BTC" if relative is not None and relative > 0.05
                          else "أضعف من BTC" if relative is not None and relative < -0.05
                          else "قريب من BTC" if relative is not None else "غير متاح")
        return jsonify({
            "project": "RL-k6", "status": "ok", "source": "closed_local_candles",
            "symbol": symbol, "timeframe": timeframe,
            "selected": {"price": f"{selected['close']:.4f}", "change": pct(selected["change"]),
                    "trend": selected_label, "strength": strength_label(selected["strength"])},
            "compare": {"value": pct(relative), "change": pct(selected["change"]),
                        "trend": relative_label, "strength": "مقارنة 20 شمعة"},
            "trend": {"value": selected_label, "change": pct(selected["change"]),
                      "dir": selected_label, "power": strength_label(selected["strength"])},
            "rs": {"value": pct(relative), "change": pct(selected["change"]),
                   "trend": relative_label, "level": (
                       "تفوق" if relative is not None and relative > 0.05 else
                       "تراجع" if relative is not None and relative < -0.05 else
                       "متوازن" if relative is not None else "غير متاح")},
            "live_orders": False, "paper_trading": False,
        })
    except FileNotFoundError as exc:
        return jsonify({"project": "RL-k6", "status": "unavailable",
                        "message": str(exc), "live_orders": False,
                        "paper_trading": False}), 503
    except ValueError as exc:
        return jsonify({"project": "RL-k6", "status": "insufficient_data",
                        "message": str(exc), "live_orders": False,
                        "paper_trading": False}), 422
    except Exception as exc:
        app.logger.exception("Failed to calculate market gauges")
        return jsonify({"project": "RL-k6", "status": "error",
                        "message": str(exc), "live_orders": False,
                        "paper_trading": False}), 500



if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )
