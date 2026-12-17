"""Promotion gates based exclusively on held-out out-of-sample test metrics."""
import math

REQUIRED = ("accuracy", "balanced_accuracy", "macro_f1", "log_loss", "brier_score")

def validate_model_report(report, min_rows=30, max_log_loss=1.5, max_brier=0.8):
    if not isinstance(report, dict):
        raise TypeError("report must be a dictionary")
    if isinstance(min_rows, bool) or not isinstance(min_rows, int) or min_rows < 1:
        raise ValueError("min_rows must be a positive integer")
    for name, value in (("max_log_loss", max_log_loss), ("max_brier", max_brier)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ValueError(f"{name} must be finite and non-negative")
    metrics = report.get("test_metrics")
    if not isinstance(metrics, dict):
        raise ValueError("out-of-sample test_metrics are required")
    rows = metrics.get("rows")
    if isinstance(rows, bool) or not isinstance(rows, int) or rows < min_rows:
        raise ValueError("insufficient out-of-sample test rows")
    missing = [key for key in REQUIRED if key not in metrics]
    if missing:
        raise ValueError(f"missing test metrics: {missing}")
    values = {}
    for key in REQUIRED:
        value = metrics[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"invalid metric: {key}")
        values[key] = float(value)
    for key in ("accuracy", "balanced_accuracy", "macro_f1", "brier_score"):
        if not 0 <= values[key] <= 1:
            raise ValueError(f"{key} must be in [0,1]")
    if values["log_loss"] < 0 or values["log_loss"] > max_log_loss:
        raise ValueError("test log_loss failed promotion threshold")
    if values["brier_score"] > max_brier:
        raise ValueError("test brier_score failed promotion threshold")
    return {"approved": True, "test_rows": rows, "checks": list(REQUIRED),
            "evaluation_split": "test", "promotion_is_not_deployment": True}
