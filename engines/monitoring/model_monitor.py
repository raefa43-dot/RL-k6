"""Detect forecast quality drift against a frozen baseline."""
from engines.model_management.retraining import should_retrain
def monitor_forecast_quality(current_metrics,baseline_metrics,accuracy_drop=.05,log_loss_ratio=1.2):
 decision=should_retrain(current_metrics,baseline_metrics,accuracy_drop,log_loss_ratio)
 return {"status":"retrain_review" if decision["retrain"] else "stable","drift":decision,"automatic_retraining":False}
