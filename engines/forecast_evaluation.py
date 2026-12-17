"""Classification metrics for probabilistic forecast models.

This module evaluates model predictions only; it does not evaluate trading PnL
or execute orders.
"""
import numpy as np


def calculate_forecast_metrics(classes, targets, probabilities, calibration_bins=10):
    """Calculate multiclass discrimination and top-label calibration metrics."""
    if isinstance(calibration_bins, bool) or not isinstance(calibration_bins, int) or calibration_bins < 2:
        raise ValueError("calibration_bins must be an integer of at least 2")
    class_names = list(classes)
    if len(class_names) < 2 or any(not isinstance(name, str) or not name for name in class_names):
        raise ValueError("classes must contain at least two non-empty strings")
    if len(set(class_names)) != len(class_names):
        raise ValueError("classes must be unique")

    actual = np.asarray(list(targets), dtype=object)
    if actual.ndim != 1 or actual.size == 0:
        raise ValueError("targets must be a non-empty one-dimensional sequence")
    if any(not isinstance(value, str) or not value for value in actual):
        raise ValueError("targets must contain non-empty string labels")
    unknown = set(actual.tolist()).difference(class_names)
    if unknown:
        raise ValueError(f"evaluation target class absent from training: {sorted(unknown)}")

    probs = np.asarray(probabilities, dtype=float)
    if probs.shape != (len(actual), len(class_names)):
        raise ValueError("probabilities shape must match targets and classes")
    if not np.isfinite(probs).all() or (probs < 0).any() or (probs > 1).any():
        raise ValueError("probabilities must be finite values in [0, 1]")
    if not np.allclose(probs.sum(axis=1), 1.0, rtol=1e-7, atol=1e-9):
        raise ValueError("each probability row must sum to 1")

    class_index = {name: index for index, name in enumerate(class_names)}
    actual_indices = np.asarray([class_index[label] for label in actual], dtype=int)
    predicted_indices = probs.argmax(axis=1)
    confidence = probs.max(axis=1)
    correct = predicted_indices == actual_indices
    confusion = np.zeros((len(class_names), len(class_names)), dtype=int)
    np.add.at(confusion, (actual_indices, predicted_indices), 1)

    per_class = {}
    precisions, recalls, f1_scores = [], [], []
    for index, name in enumerate(class_names):
        true_positive = int(confusion[index, index])
        support = int(confusion[index].sum())
        predicted_count = int(confusion[:, index].sum())
        precision = true_positive / predicted_count if predicted_count else 0.0
        recall = true_positive / support if support else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        precisions.append(precision)
        recalls.append(recall)
        f1_scores.append(f1)
        per_class[name] = {
            "precision": float(precision),
            "recall": float(recall),
            "f1_score": float(f1),
            "support": support,
        }

    one_hot = np.eye(len(class_names))[actual_indices]
    selected = np.clip(probs[np.arange(len(actual)), actual_indices], 1e-15, 1.0)
    brier = float(np.mean(np.sum((probs - one_hot) ** 2, axis=1)))
    ece = 0.0
    bins = []
    edges = np.linspace(0.0, 1.0, calibration_bins + 1)
    for bin_index in range(calibration_bins):
        lower, upper = float(edges[bin_index]), float(edges[bin_index + 1])
        mask = (confidence >= lower) & (
            confidence <= upper if bin_index == calibration_bins - 1 else confidence < upper
        )
        count = int(mask.sum())
        accuracy = float(correct[mask].mean()) if count else None
        mean_confidence = float(confidence[mask].mean()) if count else None
        if count:
            ece += count / len(actual) * abs(accuracy - mean_confidence)
        bins.append({
            "lower": lower,
            "upper": upper,
            "count": count,
            "accuracy": accuracy,
            "mean_confidence": mean_confidence,
        })

    return {
        "rows": int(len(actual)),
        "accuracy": float(correct.mean()),
        "balanced_accuracy": float(np.mean(recalls)),
        "macro_precision": float(np.mean(precisions)),
        "macro_recall": float(np.mean(recalls)),
        "macro_f1": float(np.mean(f1_scores)),
        "log_loss": float(-np.log(selected).mean()),
        "brier_score": brier,
        "mean_confidence": float(confidence.mean()),
        "expected_calibration_error": float(ece),
        "classes": class_names,
        "per_class": per_class,
        "confusion_matrix": confusion.tolist(),
        "calibration": {"method": "top_label_equal_width", "bins": bins},
    }
