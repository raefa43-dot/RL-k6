"""Market-wide sentiment and BTC-relative performance indicators."""
import json
import math
from datetime import datetime, timezone
from urllib.request import Request, urlopen

FEAR_GREED_URL = "https://api.alternative.me/fng/?limit=1&format=json"
MAX_FEAR_GREED_BYTES = 64_000


def parse_fear_greed(payload, now=None):
    """Validate Alternative.me Fear & Greed response and normalize its timestamp."""
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list) or not payload["data"]:
        raise ValueError("Fear & Greed response has no data records")
    record = payload["data"][0]
    if not isinstance(record, dict):
        raise ValueError("Fear & Greed record must be an object")
    raw_value = record.get("value")
    if isinstance(raw_value, bool):
        raise ValueError("Fear & Greed value must be an integer from 0 to 100")
    try:
        value = int(raw_value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Fear & Greed value must be an integer from 0 to 100") from exc
    if str(value) != str(raw_value).strip() or not 0 <= value <= 100:
        raise ValueError("Fear & Greed value must be an integer from 0 to 100")
    raw_timestamp = record.get("timestamp")
    if isinstance(raw_timestamp, bool):
        raise ValueError("Fear & Greed timestamp is invalid")
    try:
        timestamp = int(raw_timestamp)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Fear & Greed timestamp is invalid") from exc
    if str(timestamp) != str(raw_timestamp).strip() or timestamp <= 0:
        raise ValueError("Fear & Greed timestamp is invalid")
    try:
        published = datetime.fromtimestamp(timestamp, tz=timezone.utc)
    except (OverflowError, OSError, ValueError) as exc:
        raise ValueError("Fear & Greed timestamp is out of range") from exc
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    age_seconds = (current - published).total_seconds()
    if age_seconds < -300:
        raise ValueError("Fear & Greed timestamp is in the future")
    classification = str(record.get("value_classification") or "").strip()
    if not classification:
        raise ValueError("Fear & Greed classification is missing")
    return {
        "status": "ok" if age_seconds <= 48 * 3600 else "stale",
        "value": value,
        "classification": classification,
        "timestamp": published.isoformat(),
        "source": "Alternative.me",
        "source_url": FEAR_GREED_URL,
        "age_hours": round(max(0.0, age_seconds) / 3600.0, 2),
    }


def fetch_fear_greed(timeout=8, now=None):
    """Fetch the public Fear & Greed index; failures are isolated from market data."""
    try:
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be a positive finite number")
        request = Request(
            FEAR_GREED_URL,
            headers={"User-Agent": "RL-k6-MarketResearch/1.0", "Accept": "application/json"},
        )
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_FEAR_GREED_BYTES + 1)
        if len(raw) > MAX_FEAR_GREED_BYTES:
            raise ValueError("Fear & Greed response exceeds size limit")
        return parse_fear_greed(json.loads(raw.decode("utf-8")), now=now)
    except Exception as exc:
        return {
            "status": "unavailable",
            "value": None,
            "classification": None,
            "timestamp": None,
            "source": "Alternative.me",
            "source_url": FEAR_GREED_URL,
            "error": f"{type(exc).__name__}: {exc}",
        }


def _valid_close_series(candles):
    """Return a timestamp map; reject the entire series on ambiguous candle data."""
    if not isinstance(candles, list) or not candles:
        return {}
    values = {}
    for candle in candles:
        if not isinstance(candle, dict):
            return {}
        raw_timestamp = candle.get("timestamp")
        close = candle.get("close")
        if isinstance(raw_timestamp, bool) or isinstance(close, bool):
            return {}
        try:
            timestamp = int(raw_timestamp)
            numeric_close = float(close)
        except (TypeError, ValueError, OverflowError):
            return {}
        if str(timestamp) != str(raw_timestamp).strip():
            return {}
        if timestamp <= 0 or not math.isfinite(numeric_close) or numeric_close <= 0 or timestamp in values:
            return {}
        values[timestamp] = numeric_close
    return values


def calculate_relative_strength(results, reference_symbol="BTC/USDT", lookback=20):
    """Compare each asset's close-to-close return with BTC on common candle times."""
    if isinstance(lookback, bool) or not isinstance(lookback, int) or lookback < 1:
        raise ValueError("lookback must be a positive integer")
    if not isinstance(results, list):
        raise ValueError("results must be a list")
    if not isinstance(reference_symbol, str) or not reference_symbol.strip():
        raise ValueError("reference_symbol must be a non-empty string")
    by_key = {}
    for item in results:
        if not isinstance(item, dict):
            continue
        symbol, timeframe = item.get("symbol"), item.get("timeframe")
        if not isinstance(symbol, str) or not isinstance(timeframe, str):
            continue
        key = (symbol, timeframe)
        if key in by_key:
            by_key[key] = None
        else:
            by_key[key] = item

    timeframes = sorted({timeframe for symbol, timeframe in by_key if symbol != reference_symbol})
    comparisons = []
    for timeframe in timeframes:
        benchmark_item = by_key.get((reference_symbol, timeframe))
        benchmark_valid = (
            isinstance(benchmark_item, dict)
            and benchmark_item.get("status") == "ok"
        )
        benchmark = _valid_close_series(benchmark_item.get("candles")) if benchmark_valid else {}
        for (symbol, item_timeframe), item in sorted(by_key.items()):
            if item_timeframe != timeframe or symbol == reference_symbol:
                continue
            asset = _valid_close_series(item.get("candles")) if isinstance(item, dict) and item.get("status") == "ok" else {}
            common = sorted(set(asset).intersection(benchmark))
            if len(common) < lookback + 1:
                comparisons.append({
                    "symbol": symbol, "timeframe": timeframe,
                    "reference_symbol": reference_symbol, "status": "insufficient_data",
                    "lookback_candles": lookback,
                })
                continue
            window = common[-(lookback + 1):]
            asset_return = (asset[window[-1]] / asset[window[0]] - 1.0) * 100.0
            benchmark_return = (benchmark[window[-1]] / benchmark[window[0]] - 1.0) * 100.0
            relative_pct = asset_return - benchmark_return
            ratio_pct = ((1.0 + asset_return / 100.0) /
                         (1.0 + benchmark_return / 100.0) - 1.0) * 100.0
            if not all(math.isfinite(v) for v in (asset_return, benchmark_return, relative_pct, ratio_pct)):
                status, direction = "invalid_calculation", "unavailable"
            else:
                status = "ok"
                direction = "outperforming" if relative_pct > 0.25 else (
                    "underperforming" if relative_pct < -0.25 else "in_line"
                )
            comparisons.append({
                "symbol": symbol, "timeframe": timeframe,
                "reference_symbol": reference_symbol, "status": status,
                "direction": direction,
                "asset_return_pct": round(asset_return, 4),
                "benchmark_return_pct": round(benchmark_return, 4),
                "relative_return_pct": round(relative_pct, 4),
                "relative_strength_ratio_pct": round(ratio_pct, 4),
                "lookback_candles": lookback,
                "start_timestamp": window[0], "end_timestamp": window[-1],
            })
    return comparisons
