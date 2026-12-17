import unittest
import numpy as np
import pandas as pd

from engines.forecast_inference import predict_forecast


class FakeModel:
    feature_columns_ = ["x", "y"]
    classes_ = ["DOWN", "UP"]

    def predict_proba(self, features):
        return np.tile([0.2, 0.8], (len(features), 1))


class ForecastInferenceTests(unittest.TestCase):
    def setUp(self):
        self.features = pd.DataFrame({"x": [1.0, 2.0], "y": [3.0, 4.0]})

    def test_returns_class_confidence_and_probabilities(self):
        metadata = pd.DataFrame(
            {"timestamp": [100, 200], "symbol": ["BTC/USDT", "ETH/USDT"]},
            index=self.features.index,
        )
        result = predict_forecast(FakeModel(), self.features, metadata)
        self.assertEqual(result["forecast"].tolist(), ["UP", "UP"])
        np.testing.assert_allclose(result["forecast_confidence"], [0.8, 0.8])
        self.assertIn("probability_DOWN", result)
        self.assertIn("probability_UP", result)
        self.assertFalse(result["live_trading"].any())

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
        class BadModel(FakeModel):
            def predict_proba(self, features):
                return np.tile([0.2, 0.2], (len(features), 1))
        with self.assertRaisesRegex(ValueError, "sum to one"):
            predict_forecast(BadModel(), self.features)

    def test_rejects_non_finite_probability_output(self):
        class BadModel(FakeModel):
            def predict_proba(self, features):
                return np.tile([np.nan, 1.0], (len(features), 1))
        with self.assertRaisesRegex(ValueError, "finite"):
            predict_forecast(BadModel(), self.features)

    def test_rejects_misaligned_metadata(self):
        metadata = pd.DataFrame({"timestamp": [1]}, index=[9])
        with self.assertRaisesRegex(ValueError, "aligned"):
            predict_forecast(FakeModel(), self.features, metadata)


if __name__ == "__main__":
    unittest.main()
