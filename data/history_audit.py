from data.storage import load_candles
from data.candle_validator import TIMEFRAME_MS


def audit_history(symbol, timeframe):
    df = load_candles(symbol, timeframe)

    interval = TIMEFRAME_MS[timeframe]
    timestamps = df["timestamp"].astype("int64")

    differences = timestamps.diff().dropna()

    duplicate_count = int(timestamps.duplicated().sum())
    backward_count = int((differences <= 0).sum())
    gap_count = int((differences > interval).sum())

    missing_candles = int(
        sum(
            max(0, (int(delta) // interval) - 1)
            for delta in differences
            if delta > interval
        )
    )

    alignment_errors = int(
        (timestamps % interval != 0).sum()
    )

    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "candles": len(df),
        "duplicates": duplicate_count,
        "backward_or_equal_timestamps": backward_count,
        "gap_events": gap_count,
        "estimated_missing_candles": missing_candles,
        "timestamp_alignment_errors": alignment_errors,
        "first_datetime": str(df["datetime"].iloc[0]),
        "last_datetime": str(df["datetime"].iloc[-1]),
        "status": (
            "CLEAN"
            if duplicate_count == 0
            and backward_count == 0
            and gap_count == 0
            and alignment_errors == 0
            else "NEEDS_REVIEW"
        ),
    }
