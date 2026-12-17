"""Promotion gates for probabilistic forecast models."""
import math
REQUIRED=("accuracy","balanced_accuracy","macro_f1","log_loss","brier_score")
def validate_model_report(report, min_rows=30, max_log_loss=1.5, max_brier=0.8):
    if not isinstance(report,dict): raise TypeError("report must be a dictionary")
    metrics=report.get("test_metrics")
    if not isinstance(metrics,dict): raise ValueError("out-of-sample test_metrics are required")
    if isinstance(metrics.get("rows"),bool) or not isinstance(metrics.get("rows"),int) or metrics["rows"]<min_rows: raise ValueError("insufficient out-of-sample test rows")
    missing=[key for key in REQUIRED if key not in metrics]
    if missing: raise ValueError(f"missing test metrics: {missing}")
    for key in REQUIRED:
        value=metrics[key]
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value): raise ValueError(f"invalid metric: {key}")
    if not 0<=metrics["accuracy"]<=1 or not 0<=metrics["balanced_accuracy"]<=1 or not 0<=metrics["macro_f1"]<=1: raise ValueError("bounded metrics must be in [0,1]")
    if metrics["log_loss"]<0 or metrics["log_loss"]>max_log_loss: raise ValueError("test log_loss failed promotion threshold")
    if metrics["brier_score"]<0 or metrics["brier_score"]>max_brier: raise ValueError("test brier_score failed promotion threshold")
    return {"approved":True,"test_rows":metrics["rows"],"checks":list(REQUIRED)}
