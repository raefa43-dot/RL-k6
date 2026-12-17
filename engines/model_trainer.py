"""Train, validate and persist probabilistic forecast models.

The trainer fits preprocessing on training rows only, supports chronological
validation-based early stopping, and reserves the test partition for final
out-of-sample evaluation. Research only; no order execution is performed.
"""
import json
import os
import pickle
import tempfile
from pathlib import Path
from numbers import Integral, Real

import numpy as np
import pandas as pd
from engines.forecast_evaluation import calculate_forecast_metrics

DEFAULT_MODEL_PATH = Path("storage/models/forecast_model.pkl")
DEFAULT_REPORT_PATH = Path("reports/model_trainer.json")


def _softmax(logits):
    shifted = logits - np.max(logits, axis=1, keepdims=True)
    exp_values = np.exp(shifted)
    exp_sum = exp_values.sum(axis=1, keepdims=True)
    return np.divide(exp_values, exp_sum, out=np.zeros_like(exp_values), where=exp_sum > 0)


def _validate_labels(targets, minimum_rows=2):
    values = pd.Series(targets).reset_index(drop=True)
    if len(values) < minimum_rows or values.isna().any():
        raise ValueError("targets must contain enough non-null labels")
    labels = values.astype(str)
    if (labels.str.len() == 0).any():
        raise ValueError("target labels must not be empty")
    return labels


class ProbabilisticClassifier:
    """Multiclass softmax classifier with train-fitted preprocessing."""

    def __init__(self, learning_rate=0.1, epochs=1200, l2=1e-3,
                 patience=100, min_delta=1e-6):
        if (isinstance(learning_rate, bool) or not isinstance(learning_rate, Real)
                or not np.isfinite(learning_rate) or learning_rate <= 0):
            raise ValueError("learning_rate must be a finite positive number")
        if isinstance(epochs, bool) or not isinstance(epochs, Integral) or epochs < 1:
            raise ValueError("epochs must be a positive integer")
        if (isinstance(l2, bool) or not isinstance(l2, Real)
                or not np.isfinite(l2) or l2 < 0):
            raise ValueError("l2 must be a finite non-negative number")
        if isinstance(patience, bool) or not isinstance(patience, Integral) or patience < 1:
            raise ValueError("patience must be a positive integer")
        if (isinstance(min_delta, bool) or not isinstance(min_delta, Real)
                or not np.isfinite(min_delta) or min_delta < 0):
            raise ValueError("min_delta must be a finite non-negative number")
        self.learning_rate = float(learning_rate)
        self.epochs = int(epochs)
        self.l2 = float(l2)
        self.patience = int(patience)
        self.min_delta = float(min_delta)

    @staticmethod
    def _as_frame(features):
        if not isinstance(features, pd.DataFrame) or features.empty:
            raise ValueError("features must be a non-empty DataFrame")
        if features.columns.duplicated().any():
            raise ValueError("feature columns must be unique")
        if any(not isinstance(column, str) or not column for column in features.columns):
            raise ValueError("feature names must be non-empty strings")
        return features.copy()

    def _fit_preprocessor(self, features):
        self.feature_columns_ = list(features.columns)
        self.numeric_columns_, self.categorical_columns_ = [], []
        self.medians_, self.means_, self.scales_, self.categories_ = {}, {}, {}, {}
        for column in self.feature_columns_:
            series = features[column]
            numeric = pd.to_numeric(series, errors="coerce")
            if series.notna().sum() == numeric.notna().sum():
                values = numeric.to_numpy(dtype=float, copy=True)
                values[~np.isfinite(values)] = np.nan
                finite = values[np.isfinite(values)]
                median = float(np.median(finite)) if finite.size else 0.0
                filled = np.where(np.isfinite(values), values, median)
                mean, scale = float(filled.mean()), float(filled.std())
                if scale < 1e-12:
                    scale = 1.0
                self.numeric_columns_.append(column)
                self.medians_[column], self.means_[column], self.scales_[column] = median, mean, scale
            else:
                self.categorical_columns_.append(column)
                values = series.astype("string").fillna("__MISSING__")
                self.categories_[column] = sorted(values.unique().tolist())

    def _transform(self, features):
        features = self._as_frame(features)
        if list(features.columns) != self.feature_columns_:
            raise ValueError("feature columns/order do not match trained model")
        blocks = []
        for column in self.numeric_columns_:
            values = pd.to_numeric(features[column], errors="coerce").to_numpy(dtype=float, copy=True)
            values[~np.isfinite(values)] = np.nan
            values = np.where(np.isfinite(values), values, self.medians_[column])
            blocks.append(((values - self.means_[column]) / self.scales_[column])[:, None])
        for column in self.categorical_columns_:
            values = features[column].astype("string").fillna("__MISSING__").tolist()
            categories = self.categories_[column]
            blocks.append(np.column_stack([
                np.asarray([value == category for value in values], dtype=float)
                for category in categories
            ]))
        if not blocks:
            raise ValueError("at least one usable feature is required")
        matrix = np.concatenate(blocks, axis=1)
        if not np.isfinite(matrix).all():
            raise ValueError("transformed features contain non-finite values")
        return matrix

    def fit(self, features, targets, validation_data=None):
        features = self._as_frame(features)
        labels = _validate_labels(targets)
        if len(features) != len(labels):
            raise ValueError("training features and targets must be aligned")
        self.classes_ = sorted(labels.unique().tolist())
        if len(self.classes_) < 2:
            raise ValueError("training target must contain at least two classes")
        self._fit_preprocessor(features)
        matrix = self._transform(features)
        class_index = {name: index for index, name in enumerate(self.classes_)}
        y = np.asarray([class_index[name] for name in labels], dtype=int)
        one_hot = np.eye(len(self.classes_))[y]
        design = np.column_stack([np.ones(len(matrix)), matrix])

        validation_design = validation_one_hot = None
        if validation_data is not None:
            if not isinstance(validation_data, (tuple, list)) or len(validation_data) != 2:
                raise ValueError("validation_data must be a (features, targets) pair")
            validation_features = self._as_frame(validation_data[0])
            validation_labels = _validate_labels(validation_data[1], minimum_rows=1)
            if len(validation_features) != len(validation_labels):
                raise ValueError("validation features and targets must be aligned")
            unknown = set(validation_labels).difference(self.classes_)
            if unknown:
                raise ValueError(f"validation target classes absent from training: {sorted(unknown)}")
            validation_matrix = self._transform(validation_features)
            validation_design = np.column_stack([np.ones(len(validation_matrix)), validation_matrix])
            validation_indices = np.asarray([class_index[name] for name in validation_labels])
            validation_one_hot = np.eye(len(self.classes_))[validation_indices]

        weights = np.zeros((design.shape[1], len(self.classes_)), dtype=float)
        best_weights = weights.copy()
        best_loss = float("inf")
        stale_epochs = 0
        self.epochs_trained_ = 0
        self.best_validation_loss_ = None
        for epoch in range(self.epochs):
            probabilities = _softmax(design @ weights)
            gradient = design.T @ (probabilities - one_hot) / len(y)
            gradient[1:] += self.l2 * weights[1:]
            weights -= self.learning_rate * gradient
            self.epochs_trained_ = epoch + 1

            if validation_design is not None:
                validation_probabilities = _softmax(validation_design @ weights)
                chosen = np.clip((validation_probabilities * validation_one_hot).sum(axis=1), 1e-15, 1.0)
                validation_loss = float(-np.log(chosen).mean())
                if best_loss - validation_loss > self.min_delta:
                    best_loss, best_weights, stale_epochs = validation_loss, weights.copy(), 0
                else:
                    stale_epochs += 1
                if stale_epochs >= self.patience:
                    break

        if validation_design is not None:
            weights = best_weights
            self.best_validation_loss_ = best_loss
        self.weights_ = weights
        return self

    def predict_proba(self, features):
        if not hasattr(self, "weights_"):
            raise ValueError("model is not fitted")
        matrix = self._transform(features)
        probabilities = _softmax(np.column_stack([np.ones(len(matrix)), matrix]) @ self.weights_)
        if not np.isfinite(probabilities).all():
            raise ValueError("model produced non-finite probabilities")
        return probabilities

    def predict(self, features):
        probabilities = self.predict_proba(features)
        return np.asarray(self.classes_, dtype=object)[probabilities.argmax(axis=1)]


def _metrics(model, features, targets):
    actual = _validate_labels(targets, minimum_rows=1).to_numpy()
    probabilities = model.predict_proba(features)
    return calculate_forecast_metrics(model.classes_, actual, probabilities)


def _class_counts(targets):
    labels = _validate_labels(targets, minimum_rows=1)
    counts = labels.value_counts().to_dict()
    return {name: int(counts.get(name, 0)) for name in sorted(labels.unique())}

def _atomic_write(path, payload, binary=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        mode = "wb" if binary else "w"
        kwargs = {} if binary else {"encoding": "utf-8"}
        with os.fdopen(descriptor, mode, **kwargs) as output:
            output.write(payload)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


def train_model(split, target_column="target", model_path=DEFAULT_MODEL_PATH,
                report_path=DEFAULT_REPORT_PATH, learning_rate=0.1, epochs=1200,
                l2=1e-3, patience=100, min_delta=1e-6):
    """Train on train, early-stop on validation, and evaluate once on test."""
    if not isinstance(split, dict) or not all(name in split for name in ("train", "test")):
        raise ValueError("split must contain train and test partitions")
    train_part, test_part = split["train"], split["test"]
    validation_part = split.get("validation")
    for name, part in (("train", train_part), ("validation", validation_part), ("test", test_part)):
        if part is None and name == "validation":
            continue
        if not isinstance(part, dict) or "features" not in part or "targets" not in part:
            raise ValueError(f"{name} partition must contain features and targets")
        if not isinstance(part["features"], pd.DataFrame) or part["features"].empty:
            raise ValueError(f"{name} features must be a non-empty DataFrame")
        if not isinstance(part["targets"], pd.DataFrame) or part["targets"].empty:
            raise ValueError(f"{name} targets must be a non-empty DataFrame")
        if target_column not in part["targets"]:
            raise ValueError(f"target column not found in {name}: {target_column}")
        if len(part["features"]) != len(part["targets"]):
            raise ValueError(f"{name} features and targets must be aligned")

    model = ProbabilisticClassifier(learning_rate, epochs, l2, patience, min_delta)
    validation_data = None if validation_part is None else (
        validation_part["features"], validation_part["targets"][target_column])
    model.fit(train_part["features"], train_part["targets"][target_column],
              validation_data=validation_data)
    training_metrics = _metrics(model, train_part["features"], train_part["targets"][target_column])
    test_metrics = _metrics(model, test_part["features"], test_part["targets"][target_column])
    validation_metrics = None
    if validation_part is not None:
        validation_metrics = _metrics(model, validation_part["features"], validation_part["targets"][target_column])

    model_file, report_file = Path(model_path), Path(report_path)
    _atomic_write(model_file, pickle.dumps(model, protocol=pickle.HIGHEST_PROTOCOL), binary=True)
    report = {
        "report_schema_version": 2,
        "engine": "model_trainer",
        "model_format": "project_pickle_v1",
        "metric_definitions": {
            "training_metrics": "in_sample_diagnostic",
            "validation_metrics": "chronological_validation_after_early_stopping",
            "test_metrics": "final_chronological_out_of_sample",
            "brier_score": "multiclass_sum_squared_error_per_row",
            "expected_calibration_error": "top_label_equal_width_bins",
        },
        "class_counts": {
            "train": _class_counts(train_part["targets"][target_column]),
            "validation": {} if validation_part is None else _class_counts(validation_part["targets"][target_column]),
            "test": _class_counts(test_part["targets"][target_column]),
        },
        "training_metrics": training_metrics,
        "target_column": target_column,
        "evaluation": "chronological_out_of_sample_test",
        "training_rows": int(len(train_part["features"])),
        "validation_rows": 0 if validation_part is None else int(len(validation_part["features"])),
        "test_rows": int(len(test_part["features"])),
        "feature_columns": list(model.feature_columns_),
        "training_classes": list(model.classes_),
        "epochs_requested": model.epochs,
        "epochs_trained": model.epochs_trained_,
        "early_stopping": validation_part is not None,
        "best_validation_loss": model.best_validation_loss_,
        "validation_metrics": validation_metrics,
        "test_metrics": test_metrics,
        "metrics": test_metrics,  # backward-compatible alias for existing reports/tests
        "preprocessing_fit_partition": "train",
        "live_trading": False,
    }
    _atomic_write(report_file, json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    return {"model_path": str(model_file), "report_path": str(report_file), **report}


def load_model(path=DEFAULT_MODEL_PATH):
    """Load a trusted project artifact; pickle must never come from untrusted sources."""
    with Path(path).open("rb") as source:
        model = pickle.load(source)
    if not isinstance(model, ProbabilisticClassifier) or not hasattr(model, "weights_"):
        raise ValueError("artifact is not a fitted project ProbabilisticClassifier")
    if not getattr(model, "feature_columns_", None) or not getattr(model, "classes_", None):
        raise ValueError("model artifact is missing its fitted schema")
    return model
