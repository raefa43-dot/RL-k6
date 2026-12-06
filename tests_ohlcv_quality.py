from pathlib import Path
import pandas as pd
import numpy as np
import json
from datetime import datetime, timezone

DATA_DIR = Path("storage/candles")
REPORT_DIR = Path("reports")
REPORT_DIR.mkdir(exist_ok=True)

files = sorted(DATA_DIR.glob("*.csv"))

summary = []
total_rows = 0
total_errors = 0
total_warnings = 0

print("=" * 55)
print("RL-k6 OHLCV DATA QUALITY AUDIT")
print("=" * 55)

for path in files:
    df = pd.read_csv(path)
    original_rows = len(df)

    required = ["timestamp", "open", "high", "low", "close", "volume"]
    missing_columns = [c for c in required if c not in df.columns]

    if missing_columns:
        print("FAIL:", path.name, "MISSING COLUMNS:", missing_columns)
        summary.append({
            "file": path.name,
            "rows": original_rows,
            "status": "FAIL",
            "errors": ["MISSING_COLUMNS"]
        })
        total_errors += 1
        continue

    errors = []
    warnings = []

    numeric = df[required].apply(pd.to_numeric, errors="coerce")

    if numeric.isna().any().any():
        errors.append("MISSING_OR_NON_NUMERIC")

    values = numeric.replace([np.inf, -np.inf], np.nan)

    if values.isna().any().any():
        errors.append("INFINITE_OR_INVALID_VALUES")

    prices = values[["open", "high", "low", "close"]]
    volume = values["volume"]

    if (prices <= 0).any().any():
        errors.append("NON_POSITIVE_PRICE")

    if (volume < 0).any():
        errors.append("NEGATIVE_VOLUME")

    if (
        (values["high"] < values["low"])
        | (values["high"] < values["open"])
        | (values["high"] < values["close"])
        | (values["low"] > values["open"])
        | (values["low"] > values["close"])
    ).any():
        errors.append("OHLC_RELATION_INVALID")

    if (volume == 0).any():
        warnings.append("ZERO_VOLUME")

    if (values["high"] == values["low"]).any():
        warnings.append("ZERO_PRICE_RANGE")

    candle_range = (
        (values["high"] - values["low"])
        / values["open"]
    )

    extreme = candle_range > 0.20
    if extreme.any():
        warnings.append(f"EXTREME_RANGE_{int(extreme.sum())}")

    timestamp = pd.to_numeric(df["timestamp"], errors="coerce")
    if timestamp.isna().any():
        errors.append("INVALID_TIMESTAMP")

    total_rows += original_rows
    total_errors += len(errors)
    total_warnings += len(warnings)

    status = "PASS" if not errors else "FAIL"

    result = {
        "file": path.name,
        "rows": original_rows,
        "status": status,
        "errors": errors,
        "warnings": warnings,
        "zero_volume_rows": int((volume == 0).sum()),
        "extreme_range_rows": int(extreme.sum()),
    }

    summary.append(result)

    print(
        status, path.name,
        "| rows:", original_rows,
        "| errors:", len(errors),
        "| warnings:", len(warnings)
    )

report = {
    "created_utc": datetime.now(timezone.utc).isoformat(),
    "files_checked": len(files),
    "total_rows": total_rows,
    "total_error_categories": total_errors,
    "total_warning_categories": total_warnings,
    "results": summary,
}

output = REPORT_DIR / "ohlcv_quality_audit.json"
output.write_text(json.dumps(report, indent=2), encoding="utf-8")

print("\n" + "=" * 55)
print("FILES CHECKED:", len(files))
print("TOTAL ROWS:", total_rows)
print("ERROR CATEGORIES:", total_errors)
print("WARNING CATEGORIES:", total_warnings)
print("REPORT:", output)

if len(files) == 40 and all(x["status"] == "PASS" for x in summary):
    print("RL-k6 OHLCV QUALITY: PASSED")
else:
    print("RL-k6 OHLCV QUALITY: NEEDS REVIEW")
print("=" * 55)
