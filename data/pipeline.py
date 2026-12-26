import math
import pandas as pd

from config.markets import SYMBOLS
from config.settings import TIMEFRAMES, HISTORY_CANDLES
from data.candle_validator import TIMEFRAME_MS
from data.downloader import fetch_candles
from data.history_downloader import fetch_historical_candles
from data.download_quality import validate_download_quality, QUALITY_COUNTERS
from data.storage import load_candles, save_candles

MAX_INCREMENTAL_BATCHES = 5

def _latest_closed_timestamp(exchange, timeframe):
    """Return the latest candle opening timestamp that should be closed."""
    milliseconds = getattr(exchange, "milliseconds", None)
    if not callable(milliseconds):
        return None
    interval = TIMEFRAME_MS.get(timeframe)
    if interval is None:
        raise ValueError(f"Unsupported timeframe: {timeframe}")
    now_ms = milliseconds()
    if isinstance(now_ms, bool) or not isinstance(now_ms, (int, float)) or not math.isfinite(now_ms):
        raise ValueError("exchange milliseconds() must return a finite number")
    return (int(now_ms) // interval) * interval - interval

def _catch_up_complete(exchange, timeframe, last_timestamp, fallback):
    latest_closed = _latest_closed_timestamp(exchange, timeframe)
    if latest_closed is None:
        return bool(fallback)
    return int(last_timestamp) >= latest_closed

def _data_freshness(exchange, timeframe, last_timestamp):
    """Measure stored data against the latest expected closed candle."""
    latest_closed = _latest_closed_timestamp(exchange, timeframe)
    if latest_closed is None:
        return {"status": "unknown", "age_intervals": None, "latest_closed_timestamp": None}
    interval = TIMEFRAME_MS[timeframe]
    age = (int(latest_closed) - int(last_timestamp)) // interval
    if int(last_timestamp) > int(latest_closed):
        freshness_status = "future"
    else:
        freshness_status = "fresh" if age == 0 else "stale"
    return {
        "status": freshness_status,
        "age_intervals": int(age),
        "latest_closed_timestamp": int(latest_closed),
    }


def _quality_summary(report):
    return {field: int(report.get(field, 0)) for field in QUALITY_COUNTERS}

def _validate_overlap(local_data, downloaded_data):
    """Reject changed OHLCV values in the overlap candle."""
    columns = ("open", "high", "low", "close", "volume")
    local_row = local_data.iloc[-1]
    downloaded_row = downloaded_data.iloc[0]
    for column in columns:
        try:
            old_value = float(local_row[column])
            new_value = float(downloaded_row[column])
        except (TypeError, ValueError, KeyError) as exc:
            raise ValueError(f"Invalid overlap value in {column}: {exc}") from exc
        if not math.isfinite(old_value) or not math.isfinite(new_value):
            raise ValueError(f"Non-finite overlap value in {column}")
        if not math.isclose(old_value, new_value, rel_tol=1e-10, abs_tol=1e-12):
            raise ValueError(
                f"Incremental overlap mismatch in {column}: "
                f"stored={old_value}, received={new_value}"
            )

def _fetch_incremental_batches(exchange, symbol, timeframe, local_data, limit):
    """Fetch bounded incremental batches, preserving overlap checks."""
    cursor = int(local_data["timestamp"].iloc[-1])
    reference = local_data.iloc[[-1]].copy()
    new_frames = []
    last_batch_size = 0
    batches_used = 0
    no_more_data = False
    quality = {field: 0 for field in QUALITY_COUNTERS}
    for _ in range(MAX_INCREMENTAL_BATCHES):
        df, report = fetch_candles(exchange, symbol, timeframe, limit=limit, since=cursor)
        if df.empty:
            no_more_data = True
            break
        validate_download_quality(report, actual_rows=len(df))
        for field in QUALITY_COUNTERS:
            quality[field] += int(report.get(field, 0))
        first_timestamp = int(df["timestamp"].iloc[0])
        if first_timestamp != cursor:
            raise ValueError(
                "Incremental update overlap mismatch: "
                f"expected={cursor}, received={first_timestamp}"
            )
        _validate_overlap(reference, df)
        batches_used += 1
        last_batch_size = len(df)
        if len(df) == 1:
            no_more_data = True
            break
        new_frames.append(df.iloc[1:].copy())
        reference = df.iloc[[-1]].copy()
        cursor = int(df["timestamp"].iloc[-1])
        if len(df) < limit:
            break
    if not new_frames:
        complete = _catch_up_complete(exchange, timeframe, cursor, True)
        return None, 0, complete, batches_used, quality
    combined = pd.concat([local_data.iloc[[-1]].copy(), *new_frames], ignore_index=True)
    fallback_complete = no_more_data or last_batch_size < limit
    complete = _catch_up_complete(exchange, timeframe, cursor, fallback_complete)
    return combined, sum(len(frame) for frame in new_frames), complete, batches_used, quality

def update_market_data(exchange, symbols=None, timeframes=None, limit=100):
    """Bootstrap missing histories, then perform bounded incremental updates.

    Initial history always targets HISTORY_CANDLES of closed candles.
    The limit argument controls only the size of incremental API batches.
    """
    symbols = symbols or SYMBOLS
    timeframes = timeframes or TIMEFRAMES
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 2:
        raise ValueError("limit must be an integer >= 2")
    limit = min(limit, HISTORY_CANDLES)
    results = []
    for symbol in symbols:
        for timeframe in timeframes:
            print(f"Updating {symbol} | {timeframe}")
            try:
                try:
                    local_data = load_candles(symbol, timeframe)
                    if local_data.empty:
                        raise ValueError("Local candle storage is empty")
                    last_timestamp = int(local_data["timestamp"].iloc[-1])
                    latest_closed = _latest_closed_timestamp(exchange, timeframe)
                    if latest_closed is not None and last_timestamp > latest_closed:
                        raise ValueError(
                            "Stored latest candle is ahead of the latest closed "
                            f"{timeframe} candle: stored={last_timestamp}, "
                            f"latest_closed={latest_closed}"
                        )
                except FileNotFoundError:
                    local_data = None
                    last_timestamp = None
                if last_timestamp is not None:
                    df, new_candles, complete, batches, quality = _fetch_incremental_batches(
                        exchange, symbol, timeframe, local_data, limit
                    )
                    if df is None:
                        results.append({
                            "symbol": symbol,
                            "timeframe": timeframe,
                            "status": "NO_NEW_DATA" if complete else "PARTIAL",
                            "downloaded": 0,
                            "stored": len(local_data),
                            "catch_up_complete": complete,
                            "batches": batches,
                            "quality": quality,
                            "gaps": quality["missing_intervals"],
                            "duplicates": quality["duplicate_timestamps"],
                            "freshness": _data_freshness(exchange, timeframe, last_timestamp),
                        })
                        continue
                else:
                    df, validation = fetch_historical_candles(
                        exchange, symbol, timeframe, target=HISTORY_CANDLES,
                        batch_size=min(1000, HISTORY_CANDLES),
                    )
                    if df.empty:
                        raise RuntimeError(
                            "Empty historical response: no closed candle history is available"
                        )
                    validate_download_quality(
                        validation, require_complete=True, actual_rows=len(df)
                    )
                    new_candles = len(df)
                    complete = bool(validation.get("download_complete"))
                    batches = int(validation.get("batches_used", 0))
                    quality = _quality_summary(validation)
                storage = save_candles(df, symbol, timeframe)
                results.append({
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "status": "SUCCESS" if complete else "PARTIAL",
                    "downloaded": new_candles,
                    "stored": storage["rows"],
                    "catch_up_complete": complete,
                    "batches": batches,
                    "quality": quality,
                    "gaps": quality["missing_intervals"],
                    "duplicates": quality["duplicate_timestamps"],
                    "freshness": _data_freshness(
                        exchange, timeframe, int(df["timestamp"].iloc[-1])
                    ),
                })
            except Exception as exc:
                results.append({
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "status": "FAILED",
                    "error": f"{type(exc).__name__}: {exc}",
                })
    return results
