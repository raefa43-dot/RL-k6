"""Inference engine for persisted forecast classifiers.

This module produces research-only forecasts. It never creates or submits orders.
"""
from pathlib import Path
import pickle

import numpy as np
import pandas as pd

DEFAULT_MODEL_PATH = Path("storage/models/forecast_model.pkl")


def load_forecast_model(path=DEFAULT_MODEL_PATH):
    """Load a trusted model artifact created by engines.model_trainer."""
    model_path = Path(path)
    if not model_path.is_file():
        raise FileNotFoundError(f"Forecast model artifact not found: {model_path}")
    # Pickle can execute code: only load artifacts produced by this project.
    with model_path.open("rb") as source:
        model = pickle.load(source)
    if not callable(getattr(model, "predict_proba", None)):
        raise ValueError("Loaded artifact is not a probabilistic forecast model")
    if not getattr(model, "classes_", None):
        raise ValueError("Loaded forecast model has no fitted classes")
    if not getattr(model, "feature_columns_", None):
        raise ValueError("Loaded forecast model has no fitted feature schema")
    return model


def predict_forecast(model, features, metadata=None):
    """Return class probabilities and the winning forecast for each input row."""
    if not callable(getattr(model, "predict_proba", None)):
        raise TypeError("model must expose predict_proba")
    if not isinstance(features, pd.DataFrame) or features.empty:
        raise ValueError("features must be a non-empty DataFrame")
    if features.columns.duplicated().any():
        raise ValueError("feature columns must be unique")
    expected = list(getattr(model, "feature_columns_", []))
    if not expected or list(features.columns) != expected:
        raise ValueError("feature columns/order do not match trained model")
    classes = list(getattr(model, "classes_", []))
    if len(classes) < 2 or len(set(classes)) != len(classes):
        raise ValueError("model classes must contain at least two unique labels")
    probabilities = np.asarray(model.predict_proba(features), dtype=float)
    if probabilities.shape != (len(features), len(classes)):
        raise ValueError("model returned probabilities with an invalid shape")
    if not np.isfinite(probabilities).all() or (probabilities < 0).any():
        raise ValueError("model probabilities must be finite and non-negative")
    totals = probabilities.sum(axis=1)
    if not np.allclose(totals, 1.0, rtol=1e-7, atol=1e-9):
        raise ValueError("model probabilities must sum to one for every row")
    winners = probabilities.argmax(axis=1)
    result = pd.DataFrame(index=features.index)
    if metadata is not None:
        if not isinstance(metadata, pd.DataFrame) or not metadata.index.equals(features.index):
            raise ValueError("metadata must be a DataFrame aligned to feature rows")
        if metadata.columns.duplicated().any():
            raise ValueError("metadata columns must be unique")
        result = metadata.copy()
    result["forecast"] = [classes[index] for index in winners]
    result["forecast_confidence"] = probabilities[np.arange(len(features)), winners]
    for index, label in enumerate(classes):
        result[f"probability_{label}"] = probabilities[:, index]
    result["forecast_status"] = "OK"
    result["live_trading"] = False
    return result
