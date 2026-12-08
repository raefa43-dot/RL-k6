import json
import math
from datetime import datetime, timezone
from pathlib import Path

from config.markets import SYMBOLS
from config.settings import TIMEFRAMES, REPORTS_DIR
from data.candle_time import filter_closed_candles
from data.exchange import create_exchange, load_spot_markets, check_symbols
from data.pipeline import update_market_data
from data.storage import load_candles
from engines.features import build_features
from engines.market_regime import classify_market
from engines.market_signal import generate_market_signal


def _json_value(value):
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _market_result(symbol, timeframe):
    candles = load_candles(symbol, timeframe)
    candles = filter_closed_candles(candles, timeframe)

    if candles.empty:
        raise ValueError("No closed candles available")

    features = build_features(candles, timeframe)
    classified = classify_market(features)
    signaled = generate_market_signal(classified)
    last = signaled.iloc[-1]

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
        "timestamp": int(last["timestamp"]),
        "candle_close_time": datetime.fromtimestamp(
            close_time / 1000, tz=timezone.utc
        ).isoformat(),
        "close": _json_value(last["close"]),
        "market_regime": str(last["market_regime"]),
        "trend_regime": str(last["trend_regime"]),
        "volatility_regime": str(last["volatility_regime"]),
        "signal_status": str(last["signal_status"]),
        "market_signal": str(last["market_signal"]),
        "signal_score": _json_value(last["signal_score"]),
        "signal_strength": str(last["signal_strength"]),
        "signal_reasons": list(last["signal_reasons"]),
        "trend_strength": _json_value(last["trend_strength"]),
        "rsi_14": _json_value(last["rsi_14"]),
        "atr_pct": _json_value(last["atr_pct"]),
        "closed_candles": int(len(candles)),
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
                if update_state == "FAILED":
                    result["status"] = "stale"
                elif update_state == "PARTIAL":
                    result["status"] = "catching_up"
                else:
                    result["status"] = "ok"
                market_results.append(result)
            except Exception as exc:
                market_results.append({
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "status": "error",
                    "message": f"{type(exc).__name__}: {exc}",
                })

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
