import json
import math
from datetime import datetime, timezone
from pathlib import Path

from config.markets import SYMBOLS
from data.news_engine import fetch_market_news
from config.settings import TIMEFRAMES, REPORTS_DIR
from data.candle_time import filter_closed_candles
from data.exchange import create_exchange, load_spot_markets, check_symbols
from data.pipeline import update_market_data
from data.storage import load_candles
from engines.features import build_features
from engines.market_regime import classify_market
from engines.market_signal import generate_market_signal
from engines.backtester import backtest
from engines.performance_report import calculate_performance_report
from engines.timeframe_sync import aggregate_asof


def _json_value(value):
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _timeframe_sync_result(symbol, timeframe, target_candles):
    if timeframe == "15m":
        return {
            "status": "base_timeframe",
            "source_timeframe": "15m",
            "target_timeframe": "15m",
            "aligned": True,
        }

    try:
        as_of_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        source_candles = filter_closed_candles(
            load_candles(symbol, "15m"), "15m"
        )
        aggregate = aggregate_asof(
            source_candles, "15m", timeframe, as_of_ms
        )
        if not aggregate["is_complete"]:
            return {
                "status": "waiting_for_close",
                "source_timeframe": "15m",
                "target_timeframe": timeframe,
                "timestamp": int(aggregate["timestamp"]),
                "aligned": None,
            }

        matching = target_candles[
            target_candles["timestamp"] == aggregate["timestamp"]
        ]
        if matching.empty:
            return {
                "status": "target_candle_missing",
                "source_timeframe": "15m",
                "target_timeframe": timeframe,
                "timestamp": int(aggregate["timestamp"]),
                "aligned": False,
            }

        target = matching.iloc[-1]
        aligned = all(
            math.isclose(
                float(target[column]),
                float(aggregate[column]),
                rel_tol=1e-6,
                abs_tol=1e-8,
            )
            for column in ("open", "high", "low", "close", "volume")
        )
        return {
            "status": "aligned" if aligned else "mismatch",
            "source_timeframe": "15m",
            "target_timeframe": timeframe,
            "timestamp": int(aggregate["timestamp"]),
            "aligned": aligned,
        }
    except Exception as exc:
        return {
            "status": "unavailable",
            "source_timeframe": "15m",
            "target_timeframe": timeframe,
            "aligned": None,
            "message": f"{type(exc).__name__}: {exc}",
        }


def _market_data_status(update_status):
    """Only label a market result healthy when its stored candles are current."""
    if not isinstance(update_status, dict):
        return "stale"

    update_state = update_status.get("status")
    if update_state == "FAILED":
        return "stale"
    if update_state == "PARTIAL" or update_status.get("catch_up_complete") is not True:
        return "catching_up"

    freshness = update_status.get("freshness")
    freshness_status = (
        freshness.get("status") if isinstance(freshness, dict) else None
    )
    if freshness_status != "fresh":
        return "stale"
    if update_state in {"SUCCESS", "NO_NEW_DATA"}:
        return "ok"
    return "stale"


def _market_result(symbol, timeframe):
    candles = load_candles(symbol, timeframe)
    candles = filter_closed_candles(candles, timeframe)

    if candles.empty:
        raise ValueError("No closed candles available")

    features = build_features(candles, timeframe)
    classified = classify_market(features)
    signalled = generate_market_signal(classified)
    last = signalled.iloc[-1]

    # Historical simulation only: signals act on the following candle.
    backtest_result = backtest(signalled, timeframe)
    performance_result = calculate_performance_report(backtest_result["trades"])
    interval_close_ms = {
        "15m": 15 * 60 * 1000,
        "30m": 30 * 60 * 1000,
        "1h": 60 * 60 * 1000,
        "4h": 4 * 60 * 60 * 1000,
    }[timeframe]
    close_time = int(last["timestamp"]) + interval_close_ms

    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "timeframe_sync": _timeframe_sync_result(symbol, timeframe, candles),
        "timestamp": int(last["timestamp"]),
        "candle_close_time": datetime.fromtimestamp(
            close_time / 1000, tz=timezone.utc
        ).isoformat(),
        "close": _json_value(last["close"]),
        "market_regime": str(last["market_regime"]),
        "trend_regime": str(last["trend_regime"]),
        "volatility_regime": str(last["volatility_regime"]),
        "trend_strength": _json_value(last["trend_strength"]),
        "rsi_14": _json_value(last["rsi_14"]),
        "atr_pct": _json_value(last["atr_pct"]),
        "atr_14": _json_value(last["atr_14"]),
        "market_signal": str(last["market_signal"]),
        "signal_status": str(last["signal_status"]),
        "signal_score": _json_value(last["signal_score"]),
        "signal_strength": str(last["signal_strength"]),
        "signal_reasons": list(last["signal_reasons"]) if isinstance(last["signal_reasons"], list) else [],
        "backtest": {
            "final_capital": _json_value(backtest_result["final_capital"]),
            "total_return_pct": _json_value(backtest_result["total_return_pct"]),
            "trades_count": int(backtest_result["trades_count"]),
            "win_rate_pct": _json_value(backtest_result["win_rate_pct"]),
            "max_drawdown_pct": _json_value(backtest_result["max_drawdown_pct"]),
            "risk_per_trade_percent": _json_value(backtest_result["risk_per_trade_percent"]),
            "stop_loss_atr_multiple": _json_value(backtest_result["stop_loss_atr_multiple"]),
            "max_position_percent": _json_value(backtest_result["max_position_percent"]),
        },
        "performance": {
            key: _json_value(value)
            for key, value in performance_result.items()
        },
        "ema_10": _json_value(last["ema_10"]),
        "ema_20": _json_value(last["ema_20"]),
        "ema_50": _json_value(last["ema_50"]),
        "sma_20": _json_value(last["sma_20"]),
        "sma_50": _json_value(last["sma_50"]),
        "macd": _json_value(last["macd"]),
        "macd_signal": _json_value(last["macd_signal"]),
        "macd_histogram": _json_value(last["macd_histogram"]),
        "bb_upper": _json_value(last["bb_upper"]),
        "bb_middle": _json_value(last["bb_middle"]),
        "bb_lower": _json_value(last["bb_lower"]),
        "support_20": _json_value(last["support_20"]),
        "resistance_20": _json_value(last["resistance_20"]),
        "volume_ratio_20": _json_value(last["volume_ratio_20"]),
        "closed_candles": int(len(candles)),
        "candles": [
            {
                "timestamp": int(row["timestamp"]),
                "open": _json_value(row["open"]),
                "high": _json_value(row["high"]),
                "low": _json_value(row["low"]),
                "close": _json_value(row["close"]),
                "volume": _json_value(row["volume"]),
                "ema_20": _json_value(row["ema_20"]),
                "sma_50": _json_value(row["sma_50"]),
                "bb_upper": _json_value(row["bb_upper"]),
                "bb_middle": _json_value(row["bb_middle"]),
                "bb_lower": _json_value(row["bb_lower"]),
            }
            for _, row in classified.tail(120).iterrows()
        ],
    }




def main():
    if __import__("config.settings", fromlist=["ENABLE_LIVE_ORDERS"]).ENABLE_LIVE_ORDERS:
        raise RuntimeError("Safety guard: live orders must remain disabled")

    exchange = create_exchange()
    load_spot_markets(exchange)
    availability = check_symbols(exchange, SYMBOLS)
    available_symbols = [
        symbol for symbol, status in availability.items()
        if status == "AVAILABLE"
    ]

    if not available_symbols:
        raise RuntimeError("No configured symbols are available on Binance Spot")

    update_results = update_market_data(
        exchange,
        symbols=available_symbols,
        timeframes=TIMEFRAMES,
    )

    updates_by_key = {
        (item["symbol"], item["timeframe"]): item
        for item in update_results
    }

    market_results = []
    for symbol in SYMBOLS:
        for timeframe in TIMEFRAMES:
            availability_status = availability.get(symbol, "NOT_CHECKED")
            update_status = updates_by_key.get((symbol, timeframe))

            if availability_status != "AVAILABLE":
                market_results.append({
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "status": availability_status,
                })
                continue

            try:
                result = _market_result(symbol, timeframe)
                update_state = update_status.get("status") if update_status else "UNKNOWN"
                result["data_update_status"] = update_state
                result["catch_up_complete"] = (
                    update_status.get("catch_up_complete")
                    if update_status else None
                )
                result["status"] = _market_data_status(update_status)
                market_results.append(result)
            except Exception as exc:
                market_results.append({
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "status": "error",
                    "message": f"{type(exc).__name__}: {exc}",
                })

    news = fetch_market_news()

    success_count = sum(item["status"] == "ok" for item in market_results)
    expected_count = len(SYMBOLS) * len(TIMEFRAMES)
    payload = {
        "project": "RL-k6",
        "schema_version": 1,
        "status": "ok" if success_count == expected_count else "partial",
        "source": "binance_spot_public_market_data",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "live_orders": False,
        "paper_trading": False,
        "total_symbols": len(SYMBOLS),
        "timeframes": TIMEFRAMES,
        "successful_results": success_count,
        "total_results": expected_count,
        "symbol_availability": availability,
        "data_updates": update_results,
        "results": market_results,
        "news": news,
    }

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    output = Path(REPORTS_DIR) / "market_snapshot.json"
    output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )

    print(f"Market snapshot written: {output}")
    print(f"Market results: {success_count}/{expected_count} successful")

    computed_count = sum(
        item["status"] in {"ok", "stale", "catching_up"}
        for item in market_results
    )
    if computed_count == 0:
        raise RuntimeError("No market results could be generated")


if __name__ == "__main__":
    main()
