from datetime import datetime, timezone

import pandas as pd
from flask import Flask, render_template, jsonify, request

from config.markets import SYMBOLS
from config.settings import TIMEFRAMES
from data.storage import load_candles
from data.candle_time import filter_closed_candles
from engines.market_signal import analyze_market


app = Flask(__name__)


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/research")
def research():
    return render_template("research.html")


@app.get("/health")
def health():
    return jsonify({
        "project": "RL-k6",
        "status": "ok",
        "live_orders": False,
        "paper_trading": False,
    })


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
            analysis = analyze_market(candles, timeframe)
            regimes = analysis["enriched"]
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
                "market_signal": str(last["market_signal"]),
                "signal_score": float(last["signal_score"]) if pd.notna(last["signal_score"]) else None,
                "signal_strength": str(last["signal_strength"]),
                "signal_status": str(last["signal_status"]),
                "backtest_status": analysis["backtest_status"],
                "backtest": {
                    "final_capital": analysis["backtest"]["final_capital"],
                    "total_return_pct": analysis["backtest"]["total_return_pct"],
                    "trades_count": analysis["backtest"]["trades_count"],
                    "win_rate_pct": analysis["backtest"]["win_rate_pct"],
                    "max_drawdown_pct": analysis["backtest"]["max_drawdown_pct"],
                },
                "performance": {
                    key: value if not isinstance(value, (int, float)) or __import__("math").isfinite(value) else None
                    for key, value in analysis["performance"].items()
                },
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
