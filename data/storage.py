import os
import re
import tempfile
from pathlib import Path

import pandas as pd

from config.settings import DATA_DIR, TIMEFRAMES
from data.candle_validator import validate_ohlcv
from data.download_quality import validate_download_quality


REQUIRED_COLUMNS = [
    "timestamp",
    "open",
    "high",
    "low",
    "close",
    "volume",
]


def _file_path(symbol, timeframe):
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("Invalid trading symbol")

    if not re.fullmatch(r"[A-Za-z0-9]+/[A-Za-z0-9]+", symbol):
        raise ValueError("Invalid trading symbol format")

    if not isinstance(timeframe, str) or timeframe not in TIMEFRAMES:
        raise ValueError("Unsupported timeframe")

    safe_symbol = symbol.replace("/", "_")

    folder = (Path(DATA_DIR) / "candles").resolve()
    path = (folder / f"{safe_symbol}_{timeframe}.csv").resolve()

    if path.parent != folder:
        raise ValueError("Storage path escapes candles directory")

    folder.mkdir(parents=True, exist_ok=True)
    return path


def save_candles(df, symbol, timeframe):
    """Validate incoming candles before merging them with stored history."""

    if not isinstance(df, pd.DataFrame):
        raise ValueError("Candle data must be a pandas DataFrame")

    missing = set(REQUIRED_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")

    new_data = df[REQUIRED_COLUMNS].copy()

    # Validate the incoming batch independently.
    validated_data, report = validate_ohlcv(
        new_data.values.tolist(),
        timeframe,
    )

    validate_download_quality(
        report,
        actual_rows=len(new_data),
    )

    path = _file_path(symbol, timeframe)

    if path.exists():
        old_data = pd.read_csv(path)

        missing_old = set(REQUIRED_COLUMNS) - set(old_data.columns)
        if missing_old:
            raise ValueError(
                f"Stored data missing columns: {sorted(missing_old)}"
            )

        old_data = old_data[REQUIRED_COLUMNS].copy()

        validated_old, old_report = validate_ohlcv(
            old_data.values.tolist(),
            timeframe,
        )
        validate_download_quality(
            old_report,
            actual_rows=len(old_data),
        )

        combined = pd.concat(
            [validated_old, validated_data],
            ignore_index=True,
        )
    else:
        combined = validated_data

    combined["timestamp"] = pd.to_numeric(
        combined["timestamp"],
        errors="raise",
    )

    combined = (
        combined
        .sort_values("timestamp")
        .drop_duplicates(subset="timestamp", keep="last")
        .reset_index(drop=True)
    )

    # Atomic replacement: avoid leaving a partially written CSV.
    fd, temporary_name = tempfile.mkstemp(
        dir=str(path.parent),
        suffix=".tmp",
    )
    os.close(fd)

    try:
        combined.to_csv(temporary_name, index=False)
        os.replace(temporary_name, path)
    finally:
        if os.path.exists(temporary_name):
            os.remove(temporary_name)

    return {
        "path": str(path),
        "rows": len(combined),
        "first_timestamp": int(combined["timestamp"].iloc[0]),
        "last_timestamp": int(combined["timestamp"].iloc[-1]),
    }


def load_candles(symbol, timeframe):
    """Load locally stored candles."""

    path = _file_path(symbol, timeframe)

    if not path.exists():
        raise FileNotFoundError(f"No stored data: {path}")

    df = pd.read_csv(path)

    if df.empty:
        raise ValueError(f"Stored file is empty: {path}")

    missing = set(REQUIRED_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(
            f"Stored data missing columns: {sorted(missing)}"
        )

    validated, report = validate_ohlcv(
        df[REQUIRED_COLUMNS].values.tolist(),
        timeframe,
    )
    validate_download_quality(
        report,
        actual_rows=len(df),
    )

    validated["datetime"] = pd.to_datetime(
        validated["timestamp"],
        unit="ms",
        utc=True,
    )

    return validated
