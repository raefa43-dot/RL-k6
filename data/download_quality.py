from numbers import Integral


QUALITY_COUNTERS = (
    "invalid_structure_rows",
    "missing_intervals",
    "duplicate_timestamps",
    "invalid_numeric_rows",
    "invalid_timestamp_rows",
    "misaligned_timestamps",
    "invalid_price_rows",
)


def validate_download_quality(
    report,
    require_complete=False,
    actual_rows=None,
):
    """
    Reject downloaded data when its validation report contains errors.

    Returns True when accepted.
    Raises ValueError with explicit reasons when rejected.
    """

    if not isinstance(report, dict):
        raise ValueError("Validation report must be a dictionary")

    errors = []

    for field in QUALITY_COUNTERS:
        if field not in report:
            errors.append(f"Missing report field: {field}")
            continue

        value = report[field]

        if (
            isinstance(value, bool)
            or not isinstance(value, Integral)
            or value < 0
        ):
            errors.append(f"Invalid quality counter: {field}")
        elif value > 0:
            errors.append(f"{field}={value}")

    if actual_rows is not None:
        valid_rows = report.get("valid_rows")

        if (
            isinstance(valid_rows, bool)
            or not isinstance(valid_rows, Integral)
            or valid_rows < 0
        ):
            errors.append("Invalid or missing valid_rows")
        elif actual_rows != valid_rows:
            errors.append(
                f"Row count mismatch: actual={actual_rows}, "
                f"reported={valid_rows}"
            )

    if require_complete:
        if report.get("download_complete") is not True:
            errors.append("Historical download is incomplete")

    if errors:
        raise ValueError(
            "Download quality rejected: " + "; ".join(errors)
        )

    return True
