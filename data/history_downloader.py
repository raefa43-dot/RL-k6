import math
from data.candle_validator import validate_ohlcv, TIMEFRAME_MS


def fetch_historical_candles(
    exchange,
    symbol,
    timeframe,
    target=300,
    batch_size=1000,
):
    if timeframe not in TIMEFRAME_MS:
        raise ValueError(f"Unsupported timeframe: {timeframe}")

    if isinstance(target, bool) or not isinstance(target, int):
        raise TypeError("Target must be an integer")
    if target < 2:
        raise ValueError("Target must be at least 2")

    if isinstance(batch_size, bool) or not isinstance(batch_size, int):
        raise TypeError("Batch size must be an integer")
    if batch_size < 1:
        raise ValueError("Batch size must be at least 1")

    interval = TIMEFRAME_MS[timeframe]
    batch_size = min(batch_size, 1000)

    now_ms = exchange.milliseconds()
    last_closed_open = (now_ms // interval) * interval - interval

    since = last_closed_open - (target - 1) * interval
    rows_by_timestamp = {}
    malformed_rows = []
    duplicate_count = 0
    batches_used = 0

    while since <= last_closed_open:
        remaining = target - len(rows_by_timestamp)

        if remaining <= 0:
            break

        rows = exchange.fetch_ohlcv(
            symbol,
            timeframe=timeframe,
            since=since,
            limit=min(batch_size, remaining + 5),
        )

        if not rows:
            break

        batches_used += 1
        new_rows = 0
        progress_timestamps = []

        for row in rows:
            try:
                numeric_timestamp = float(row[0])
            except (IndexError, KeyError, TypeError, ValueError, OverflowError):
                malformed_rows.append(row)
                continue

            if not math.isfinite(numeric_timestamp) or not numeric_timestamp.is_integer():
                malformed_rows.append(row)
                continue

            timestamp = int(numeric_timestamp)

            if since <= timestamp <= last_closed_open:
                if timestamp in rows_by_timestamp:
                    duplicate_count += 1
                else:
                    new_rows += 1

                rows_by_timestamp[timestamp] = row

                if timestamp % interval == 0:
                    progress_timestamps.append(timestamp)

        if new_rows == 0 or not progress_timestamps:
            break

        latest = max(progress_timestamps)
        next_since = latest + interval

        if next_since <= since:
            raise RuntimeError("Pagination did not advance")

        since = next_since

    ordered_rows = malformed_rows + [
        rows_by_timestamp[key]
        for key in sorted(rows_by_timestamp)
    ]

    df, report = validate_ohlcv(ordered_rows, timeframe)
    report["duplicate_timestamps"] += duplicate_count

    report["target_candles"] = target
    report["download_complete"] = len(df) == target
    report["batches_used"] = batches_used

    return df, report
