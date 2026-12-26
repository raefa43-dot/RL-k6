"""Train and evaluate a probabilistic model from purged chronological splits."""

import json
import pickle
from pathlib import Path
from numbers import Integral, Real

import numpy as np
import pandas as pd

DEFAULT_MODEL_PATH = Path("storage/models/forecast_model.pkl")
DEFAULT_REPORT_PATH = Path("reports/model_trainer.json")

def _softmax(logits):
    shifted = logits - np.max(logits, axis=1, keepdims=True)
    exp_values = np.exp(shifted)
    return exp_values / exp_values.sum(axis=1, keepdims=True)

class ProbabilisticClassifier:
    """Small softmax classifier with train-fitted imputation/scaling/encoding."""
    def __init__(self, learning_rate=0.1, epochs=1200, l2=1e-3):
        if (isinstance(learning_rate, bool) or not isinstance(learning_rate, Real)
                or not np.isfinite(learning_rate) or learning_rate <= 0):
            raise ValueError("learning_rate must be a finite positive number")
        if isinstance(epochs, bool) or not isinstance(epochs, Integral) or epochs < 1:
            raise ValueError("epochs must be a positive integer")
        if (isinstance(l2, bool) or not isinstance(l2, Real)
                or not np.isfinite(l2) or l2 < 0):
            raise ValueError("l2 must be a finite non-negative number")
        self.learning_rate = float(learning_rate)
        self.epochs = int(epochs)
        self.l2 = float(l2)

    @staticmethod
    def _as_frame(features):
        if not isinstance(features, pd.DataFrame) or features.empty:
            raise ValueError("features must be a non-empty DataFrame")
        if features.columns.duplicated().any():
            raise ValueError("feature columns must be unique")
        return features.copy()

    def _fit_preprocessor(self, features):
        self.feature_columns_ = list(features.columns)
        self.numeric_columns_ = []
        self.categorical_columns_ = []
        self.medians_ = {}
        self.means_ = {}
        self.scales_ = {}
        self.categories_ = {}
        for column in self.feature_columns_:
            series = features[column]
            numeric = pd.to_numeric(series, errors="coerce")
            if series.notna().sum() == numeric.notna().sum():
                values = numeric.to_numpy(dtype=float, copy=True)
                values[~np.isfinite(values)] = np.nan
                finite = values[np.isfinite(values)]
                median = float(np.median(finite)) if finite.size else 0.0
                filled = np.where(np.isfinite(values), values, median)
                mean = float(filled.mean())
                scale = float(filled.std())
                if scale < 1e-12:
                    scale = 1.0
                self.numeric_columns_.append(column)
                self.medians_[column] = median
                self.means_[column] = mean
                self.scales_[column] = scale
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
        return np.concatenate(blocks, axis=1)

    def fit(self, features, targets):
        features = self._as_frame(features)
        target = pd.Series(targets).reset_index(drop=True)
        if len(features) != len(target) or len(target) < 2 or target.isna().any():
            raise ValueError("training features and targets must be aligned and valid")
        self.classes_ = sorted(target.astype(str).unique().tolist())
        if len(self.classes_) < 2:
            raise ValueError("training target must contain at least two classes")
        self._fit_preprocessor(features)
        matrix = self._transform(features)
        class_index = {name: index for index, name in enumerate(self.classes_)}
        y = np.asarray([class_index[str(value)] for value in target], dtype=int)
        one_hot = np.eye(len(self.classes_))[y]
        design = np.column_stack([np.ones(len(matrix)), matrix])
        weights = np.zeros((design.shape[1], len(self.classes_)), dtype=float)
        for _ in range(self.epochs):
            probabilities = _softmax(design @ weights)
            gradient = design.T @ (probabilities - one_hot) / len(y)
            gradient[1:] += self.l2 * weights[1:]
            weights -= self.learning_rate * gradient
        self.weights_ = weights
        self.temperature_ = 1.0
        return self

    def _logits(self, features):
        if not hasattr(self, "weights_"):
            raise ValueError("model is not fitted")
        matrix = self._transform(features)
        return np.column_stack([np.ones(len(matrix)), matrix]) @ self.weights_

    def predict_proba(self, features):
        temperature = float(getattr(self, "temperature_", 1.0))
        if not np.isfinite(temperature) or temperature <= 0:
            raise ValueError("model calibration temperature is invalid")
        return _softmax(self._logits(features) / temperature)

    def fit_temperature(self, features, targets):
        """Fit scalar temperature on a chronological validation partition only."""
        logits = self._logits(features)
        actual_series = pd.Series(targets).reset_index(drop=True)
        if len(actual_series) != len(logits) or actual_series.empty or actual_series.isna().any():
            raise ValueError("validation features and targets must be non-empty and aligned")
        actual = actual_series.astype(str).to_numpy()
        class_index = {name: index for index, name in enumerate(self.classes_)}
        if set(actual) != set(self.classes_):
            raise ValueError("validation partition must contain every training class")
        y = np.asarray([class_index[label] for label in actual], dtype=int)

        def nll(log_temperature):
            temperature = float(np.exp(log_temperature))
            scaled = logits / temperature
            shifted = scaled - np.max(scaled, axis=1, keepdims=True)
            log_normalizer = np.log(np.exp(shifted).sum(axis=1))
            log_prob = shifted[np.arange(len(y)), y] - log_normalizer
            return float(-np.mean(log_prob))

        baseline = nll(0.0)
        grid = np.linspace(np.log(0.05), np.log(20.0), 241)
        best_log_temperature = min(grid, key=nll)
        best_loss = nll(best_log_temperature)
        self.temperature_ = float(np.exp(best_log_temperature))
        return {
            "status": "fitted",
            "method": "scalar_temperature_scaling",
            "temperature": self.temperature_,
            "validation_rows": int(len(y)),
            "validation_log_loss_before": baseline,
            "validation_log_loss_after": best_loss,
        }

    def predict(self, features):
        probabilities = self.predict_proba(features)
        return np.asarray(self.classes_, dtype=object)[probabilities.argmax(axis=1)]

def _metrics(model, features, targets):
    if not isinstance(features, pd.DataFrame) or features.empty:
        raise ValueError("evaluation features must be a non-empty DataFrame")
    actual_series = pd.Series(targets).reset_index(drop=True)
    if actual_series.empty or len(features) != len(actual_series):
        raise ValueError("evaluation features and targets must be non-empty and aligned")
    if actual_series.isna().any():
        raise ValueError("evaluation targets must not contain missing values")
    actual = actual_series.astype(str).to_numpy()
    probabilities = model.predict_proba(features)
    if probabilities.shape != (len(actual), len(model.classes_)) or not np.isfinite(probabilities).all():
        raise ValueError("model produced invalid evaluation probabilities")
    predicted = np.asarray(model.classes_, dtype=object)[probabilities.argmax(axis=1)]
    class_index = {name: index for index, name in enumerate(model.classes_)}
    matrix = np.zeros((len(model.classes_), len(model.classes_)), dtype=int)
    for truth, guess in zip(actual, predicted):
        if truth not in class_index:
            raise ValueError(f"evaluation target class absent from training: {truth}")
        matrix[class_index[truth], class_index[guess]] += 1
    actual_indices = np.asarray([class_index[label] for label in actual])
    chosen = np.clip(probabilities[np.arange(len(actual)), actual_indices], 1e-15, 1.0)
    one_hot = np.eye(len(model.classes_))[actual_indices]
    class_metrics = {}
    predicted_counts = {}
    for label, index in class_index.items():
        support = int(matrix[index].sum())
        predicted_count = int(matrix[:, index].sum())
        true_positive = int(matrix[index, index])
        precision = true_positive / predicted_count if predicted_count else 0.0
        recall = true_positive / support if support else 0.0
        f1 = (2 * precision * recall / (precision + recall)
              if precision + recall else 0.0)
        class_metrics[label] = {
            "support": support,
            "predicted_count": predicted_count,
            "precision": float(precision),
            "recall": float(recall),
            "f1_score": float(f1),
        }
        predicted_counts[label] = predicted_count
    confidence = probabilities.max(axis=1)
    correct = (actual == predicted).astype(float)
    calibration_error = 0.0
    bin_edges = np.linspace(0.0, 1.0, 11)
    for bin_index in range(10):
        lower, upper = bin_edges[bin_index], bin_edges[bin_index + 1]
        in_bin = (confidence >= lower) & (
            confidence <= upper if bin_index == 9 else confidence < upper
        )
        if in_bin.any():
            calibration_error += float(in_bin.mean()) * abs(
                float(correct[in_bin].mean()) - float(confidence[in_bin].mean())
            )
    return {
        "rows": int(len(actual)),
        "accuracy": float(np.mean(actual == predicted)),
        "log_loss": float(-np.mean(np.log(chosen))),
        "brier_score": float(np.mean(np.sum((probabilities - one_hot) ** 2, axis=1))),
        "expected_calibration_error_10_bins": float(calibration_error),
        "classes": list(model.classes_),
        "confusion_matrix": matrix.tolist(),
        "class_metrics": class_metrics,
        "predicted_class_counts": predicted_counts,
    }

def train_model(split, target_column="target", model_path=DEFAULT_MODEL_PATH,
                report_path=DEFAULT_REPORT_PATH, learning_rate=0.1, epochs=1200, l2=1e-3):
    """Fit on train only; evaluate once on chronological out-of-sample test."""
    if not isinstance(split, dict) or not all(name in split for name in ("train", "test")):
        raise ValueError("split must contain train and test partitions")
    train_part, test_part = split["train"], split["test"]
    for name, part in (("train", train_part), ("test", test_part)):
        if not isinstance(part, dict) or "features" not in part or "targets" not in part:
            raise ValueError(f"{name} partition must contain features and targets")
        if not isinstance(part["features"], pd.DataFrame) or part["features"].empty:
            raise ValueError(f"{name} features must be a non-empty DataFrame")
        if not isinstance(part["targets"], pd.DataFrame) or part["targets"].empty:
            raise ValueError(f"{name} targets must be a non-empty DataFrame")
        if target_column not in part["targets"]:
            raise ValueError(f"target column not found in {name}: {target_column}")
        if len(part["features"]) != len(part["targets"]):
            raise ValueError(f"{name} features and targets must have matching row counts")
    validation_part = split.get("validation")
    if validation_part is not None:
        if (not isinstance(validation_part, dict)
                or "features" not in validation_part or "targets" not in validation_part
                or not isinstance(validation_part["features"], pd.DataFrame)
                or validation_part["features"].empty
                or not isinstance(validation_part["targets"], pd.DataFrame)
                or validation_part["targets"].empty
                or target_column not in validation_part["targets"]
                or len(validation_part["features"]) != len(validation_part["targets"])):
            raise ValueError("validation partition must contain non-empty aligned features and targets")

    model = ProbabilisticClassifier(learning_rate, epochs, l2)
    model.fit(train_part["features"], train_part["targets"][target_column])
    calibration = {"status": "not_available", "method": None, "temperature": 1.0}
    if validation_part is not None:
        try:
            calibration = model.fit_temperature(
                validation_part["features"], validation_part["targets"][target_column]
            )
        except ValueError as exc:
            calibration = {
                "status": "unavailable",
                "reason": str(exc),
                "method": None,
                "temperature": 1.0,
            }
            model.temperature_ = 1.0
    metrics = _metrics(model, test_part["features"], test_part["targets"][target_column])
    model_file, report_file = Path(model_path), Path(report_path)
    model_file.parent.mkdir(parents=True, exist_ok=True)
    report_file.parent.mkdir(parents=True, exist_ok=True)
    with model_file.open("wb") as output:
        pickle.dump(model, output, protocol=pickle.HIGHEST_PROTOCOL)
    report = {
        "engine": "model_trainer",
        "target_column": target_column,
        "evaluation": "chronological_out_of_sample_test",
        "training_rows": int(len(train_part["features"])),
        "feature_columns": list(model.feature_columns_),
        "training_classes": list(model.classes_),
        "class_distribution": {
            "train": {
                str(label): int(count)
                for label, count in train_part["targets"][target_column].astype(str).value_counts().items()
            },
            "test": {
                str(label): int(count)
                for label, count in test_part["targets"][target_column].astype(str).value_counts().items()
            },
        },
        "metrics": metrics,
        "calibration": calibration,
        "preprocessing_fit_partition": "train",
        "live_trading": False,
    }
    report_file.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"model_path": str(model_file), "report_path": str(report_file), **report}

def load_model(path=DEFAULT_MODEL_PATH):
    """Load a model artifact created by this engine."""
    with Path(path).open("rb") as source:
        return pickle.load(source)
