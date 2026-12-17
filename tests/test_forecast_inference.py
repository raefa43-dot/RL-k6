import pickle
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from engines.forecast_inference import load_forecast_model, predict_forecast
from engines.model_trainer import ProbabilisticClassifier


class FakeModel:
    feature_columns_ = ["x", "y"]
    classes_ = ["DOWN", "UP"]

    def __init__(self, probabilities=None):
        self.probabilities = probabilities

    def predict_proba(self, features):
        if self.probabilities is None:
            return np.tile([0.2, 0.8], (len(features), 1))
        return np.asarray(self.probabilities)


class ForecastInferenceTests(unittest.TestCase):
    def setUp(self):
        self.features = pd.DataFrame({"x": [1.0, 2.0], "y": [3.0, 4.0]})

    def test_returns_probabilities_confidence_and_quality_metrics(self):
        metadata = pd.DataFrame(
            {"timestamp": [100, 200], "symbol": ["BTC/USDT", "ETH/USDT"]},
            index=self.features.index,
        )
        result = predict_forecast(FakeModel(), self.features, metadata)
        self.assertEqual(result["forecast"].tolist(), ["UP", "UP"])
        self.assertEqual(result["forecast_action"].tolist(), ["PREDICT", "PREDICT"])
        np.testing.assert_allclose(result["forecast_confidence"], [0.8, 0.8])
        np.testing.assert_allclose(result["forecast_margin"], [0.6, 0.6])
        self.assertIn("probability_DOWN", result)
        self.assertIn("probability_UP", result)
        self.assertFalse(result["live_trading"].any())

    def test_abstains_below_confidence_threshold(self):
        result = predict_forecast(FakeModel([[0.49, 0.51], [0.2, 0.8]]),
                                  self.features, min_confidence=0.6)
        self.assertEqual(result["forecast_action"].tolist(), ["ABSTAIN", "PREDICT"])
        self.assertEqual(result["forecast_status"].tolist(), ["LOW_CONFIDENCE", "OK"])

    def test_probability_columns_remain_unique_for_normalized_class_names(self):
        class CollisionModel(FakeModel):
            classes_ = ["UP-TREND", "UP TREND"]
            def predict_proba(self, features):
                return np.tile([0.3, 0.7], (len(features), 1))

        result = predict_forecast(CollisionModel(), self.features)
        self.assertIn("probability_UP_TREND", result)
        self.assertIn("probability_UP_TREND_2", result)
        np.testing.assert_allclose(result["probability_UP_TREND"], [0.3, 0.3])
        np.testing.assert_allclose(result["probability_UP_TREND_2"], [0.7, 0.7])

    def test_rejects_metadata_that_overwrites_generated_probability_columns(self):
        metadata = pd.DataFrame(
            {"probability_UP": [0.1, 0.1]}, index=self.features.index
        )
        with self.assertRaisesRegex(ValueError, "reserved"):
            predict_forecast(FakeModel(), self.features, metadata)

    def test_rejects_invalid_threshold(self):
        for value in (-0.1, 1.1, float("nan"), True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                predict_forecast(FakeModel(), self.features, min_confidence=value)

    def test_rejects_feature_schema_mismatch(self):
        with self.assertRaisesRegex(ValueError, "feature columns/order"):
            predict_forecast(FakeModel(), self.features[["y", "x"]])

    def test_rejects_empty_or_duplicate_features(self):
        with self.assertRaises(ValueError):
            predict_forecast(FakeModel(), pd.DataFrame())
        duplicated = pd.DataFrame([[1, 2]], columns=["x", "x"])
        with self.assertRaisesRegex(ValueError, "unique"):
            predict_forecast(FakeModel(), duplicated)

    def test_rejects_invalid_probability_output(self):
        cases = ([[0.2, 0.2], [0.2, 0.8]], [[np.nan, 1.0], [0.2, 0.8]],
                 [[-0.1, 1.1], [0.2, 0.8]], [[0.2, 0.8]])
        for probabilities in cases:
            with self.subTest(probabilities=probabilities), self.assertRaises(ValueError):
                predict_forecast(FakeModel(probabilities), self.features)

    def test_rejects_misaligned_or_reserved_metadata(self):
        with self.assertRaisesRegex(ValueError, "aligned"):
            predict_forecast(FakeModel(), self.features,
                             pd.DataFrame({"timestamp": [1]}, index=[9]))
        reserved = pd.DataFrame({"forecast": ["OLD", "OLD"]})
        with self.assertRaisesRegex(ValueError, "reserved"):
            predict_forecast(FakeModel(), self.features, reserved)

    def test_rejects_invalid_model_schema(self):
        class MissingSchema:
            classes_ = np.array(["DOWN", "UP"])
            def predict_proba(self, features):
                return np.tile([0.5, 0.5], (len(features), 1))
        with self.assertRaisesRegex(ValueError, "schema"):
            predict_forecast(MissingSchema(), self.features)

    def test_load_missing_artifact(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(FileNotFoundError):
                load_forecast_model(Path(directory) / "missing.pkl")

    def test_load_rejects_wrong_artifact_type(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "wrong.pkl"
            path.write_bytes(pickle.dumps({"not": "a model"}))
            with self.assertRaisesRegex(ValueError, "ProbabilisticClassifier"):
                load_forecast_model(path)

    def test_loads_trained_project_model(self):
        model = ProbabilisticClassifier(epochs=20).fit(
            self.features, pd.Series(["DOWN", "UP"]))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "model.pkl"
            path.write_bytes(pickle.dumps(model))
            loaded = load_forecast_model(path)
            self.assertIsInstance(loaded, ProbabilisticClassifier)
            self.assertEqual(loaded.feature_columns_, ["x", "y"])


if __name__ == "__main__":
    unittest.main()
