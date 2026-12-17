"""Drift-triggered retraining decision policy; never trains or trades by itself."""
import math
def should_retrain(current_metrics, baseline_metrics, max_accuracy_drop=0.05, max_log_loss_ratio=1.2):
    for key in ("accuracy","log_loss"):
        for label,metrics in (("current",current_metrics),("baseline",baseline_metrics)):
            value=metrics.get(key) if isinstance(metrics,dict) else None
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value): raise ValueError(f"{label} {key} must be finite")
    if not 0<=max_accuracy_drop<=1 or max_log_loss_ratio<1: raise ValueError("invalid drift thresholds")
    accuracy_drop=baseline_metrics["accuracy"]-current_metrics["accuracy"]
    loss_ratio=current_metrics["log_loss"]/max(baseline_metrics["log_loss"],1e-12)
    return {"retrain":accuracy_drop>max_accuracy_drop or loss_ratio>max_log_loss_ratio,"accuracy_drop":accuracy_drop,"log_loss_ratio":loss_ratio}
