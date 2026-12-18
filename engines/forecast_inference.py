"""Validated, abstaining inference for persisted project forecast models.

Research-only: this module never creates or submits orders.
"""
from pathlib import Path
import pickle
import re

import numpy as np
import pandas as pd

DEFAULT_MODEL_PATH = Path("storage/models/forecast_model.pkl")
DEFAULT_MIN_CONFIDENCE = 0.55


def _model_schema(model):
    columns = getattr(model, "feature_columns_", None)
    classes = getattr(model, "classes_", None)
    if columns is None or classes is None:
        raise ValueError("forecast model is missing its fitted schema")
    columns, classes = list(columns), list(classes)
    if not columns or any(not isinstance(name, str) or not name for name in columns):
        raise ValueError("model feature schema must contain non-empty string names")
    if len(set(columns)) != len(columns):
        raise ValueError("model feature schema contains duplicate names")
    if len(classes) < 2 or any(not isinstance(label, str) or not label for label in classes):
        raise ValueError("model classes must contain at least two non-empty string labels")
    if len(set(classes)) != len(classes):
        raise ValueError("model classes must be unique")
    return columns, classes


def load_forecast_model(path=DEFAULT_MODEL_PATH):
    """Load and validate a trusted artifact emitted by model_trainer.

    Pickle is executable serialization. Never load artifacts from untrusted sources.
    """
    model_path = Path(path)
    if not model_path.is_file():
        raise FileNotFoundError(f"Forecast model artifact not found: {model_path}")
    with model_path.open("rb") as source:
        model = pickle.load(source)
    from engines.model_trainer import ProbabilisticClassifier
    if not isinstance(model, ProbabilisticClassifier):
        raise ValueError("artifact is not a project ProbabilisticClassifier")
    if not callable(getattr(model, "predict_proba", None)) or not hasattr(model, "weights_"):
        raise ValueError("forecast model is not fitted or lacks predict_proba")
    _model_schema(model)
    return model


def _probability_column_names(classes):
    """Return deterministic, collision-free probability column names."""
    names, used = [], set()
    for index, label in enumerate(classes):
        safe_label = re.sub(r"[^A-Za-z0-9_]+", "_", label).strip("_") or f"class_{index}"
        base = f"probability_{safe_label}"
        candidate, suffix = base, 2
        while candidate in used:
            candidate = f"{base}_{suffix}"
            suffix += 1
        used.add(candidate)
        names.append(candidate)
    return names


def predict_forecast(model, features, metadata=None, min_confidence=DEFAULT_MIN_CONFIDENCE):
    """Predict probabilities and abstain when the winning class is not confident.

    forecast_action is PREDICT only when confidence reaches the configured
    threshold; otherwise it is ABSTAIN. This is a research signal, not a trade order.
    """
    if not callable(getattr(model, "predict_proba", None)):
        raise TypeError("model must expose predict_proba")
    if (isinstance(min_confidence, bool) or not isinstance(min_confidence, (int, float))
            or not np.isfinite(min_confidence) or not 0.0 <= min_confidence <= 1.0):
        raise ValueError("min_confidence must be a finite number between zero and one")
    if not isinstance(features, pd.DataFrame) or features.empty:
        raise ValueError("features must be a non-empty DataFrame")
    if features.columns.duplicated().any():
        raise ValueError("feature columns must be unique")
    expected, classes = _model_schema(model)
    if list(features.columns) != expected:
        raise ValueError("feature columns/order do not match trained model")
    if metadata is not None:
        if not isinstance(metadata, pd.DataFrame) or not metadata.index.equals(features.index):
            raise ValueError("metadata must be a DataFrame aligned to feature rows")
        if metadata.columns.duplicated().any():
            raise ValueError("metadata columns must be unique")
        reserved = {"forecast", "forecast_confidence", "forecast_margin",
                    "forecast_entropy", "forecast_action", "forecast_status", "live_trading"}
        reserved.update(_probability_column_names(classes))
        if reserved.intersection(metadata.columns):
            raise ValueError("metadata contains reserved inference output columns")

    probabilities = np.asarray(model.predict_proba(features), dtype=float)
    if probabilities.shape != (len(features), len(classes)):
        raise ValueError("model returned probabilities with an invalid shape")
    if (not np.isfinite(probabilities).all() or (probabilities < 0).any()
            or (probabilities > 1).any()):
        raise ValueError("model probabilities must be finite and between zero and one")
    if not np.allclose(probabilities.sum(axis=1), 1.0, rtol=1e-7, atol=1e-9):
        raise ValueError("model probabilities must sum to one for every row")

    winners = probabilities.argmax(axis=1)
    ordered = np.sort(probabilities, axis=1)
    confidence = probabilities[np.arange(len(features)), winners]
    margin = ordered[:, -1] - ordered[:, -2]
    entropy_terms = np.zeros_like(probabilities)
    positive = probabilities > 0
    entropy_terms[positive] = probabilities[positive] * np.log(probabilities[positive])
    entropy = -entropy_terms.sum(axis=1) / np.log(len(classes))
    action = np.where(confidence >= min_confidence, "PREDICT", "ABSTAIN")

    result = metadata.copy() if metadata is not None else pd.DataFrame(index=features.index)
    result["forecast"] = [classes[index] for index in winners]
    result["forecast_confidence"] = confidence
    result["forecast_margin"] = margin
    result["forecast_entropy"] = entropy
    result["forecast_action"] = action
    result["forecast_status"] = np.where(action == "PREDICT", "OK", "LOW_CONFIDENCE")
    for index, column in enumerate(_probability_column_names(classes)):
        result[column] = probabilities[:, index]
    result["live_trading"] = False
    return result
