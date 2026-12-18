"""Drift-triggered retraining decision policy; never trains or trades by itself."""

import math


def should_retrain(current_metrics, baseline_metrics, max_accuracy_drop=0.05, max_log_loss_ratio=1.2):
    if not isinstance(current_metrics, dict) or not isinstance(baseline_metrics, dict):
        raise TypeError("current_metrics and baseline_metrics must be mappings")
    for key in ("accuracy", "log_loss"):
        for label, metrics in (("current", current_metrics), ("baseline", baseline_metrics)):
            value = metrics.get(key)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{label} {key} must be finite and numeric")
        if key == "accuracy":
            if not 0 <= current_metrics[key] <= 1 or not 0 <= baseline_metrics[key] <= 1:
                raise ValueError("accuracy values must be in [0,1]")
        elif current_metrics[key] < 0 or baseline_metrics[key] < 0:
            raise ValueError("log_loss values must be non-negative")

    for name, value in (("max_accuracy_drop", max_accuracy_drop), ("max_log_loss_ratio", max_log_loss_ratio)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"{name} must be finite and numeric")
    if not 0 <= max_accuracy_drop <= 1 or max_log_loss_ratio < 1:
        raise ValueError("invalid drift thresholds")

    accuracy_drop = baseline_metrics["accuracy"] - current_metrics["accuracy"]
    baseline_loss = baseline_metrics["log_loss"]
    current_loss = current_metrics["log_loss"]
    if baseline_loss == 0:
        loss_ratio = 1.0 if current_loss == 0 else None
        loss_ratio_exceeded = current_loss > 0
    else:
        loss_ratio = current_loss / baseline_loss
        loss_ratio_exceeded = loss_ratio > max_log_loss_ratio

    triggered = accuracy_drop > max_accuracy_drop or loss_ratio_exceeded
    return {
        "retrain": triggered,
        "accuracy_drop": accuracy_drop,
        "log_loss_ratio": loss_ratio,
        "log_loss_increased_from_zero_baseline": baseline_loss == 0 and current_loss > 0,
        "automatic_retraining": False,
        "requires_validation": triggered,
    }
