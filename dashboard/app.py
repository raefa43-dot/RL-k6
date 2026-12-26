from datetime import datetime, timezone
from pathlib import Path
import math

import pandas as pd
from flask import Flask, render_template, jsonify, request, send_file

from config.markets import SYMBOLS
from config.settings import TIMEFRAMES
from data.storage import load_candles
from data.candle_time import filter_closed_candles
from engines.features import build_features
from engines.market_regime import classify_market
from engines.market_signal import generate_market_signal


app = Flask(__name__)


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/research")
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


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )
