import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
import pandas as pd
from engines.data_splitter import split_forecast_dataset
from engines.model_trainer import ProbabilisticClassifier, load_model, train_model

class ModelTrainerTests(unittest.TestCase):
    def dataset(self, count=160):
        rows = []
        for timestamp in range(count):
            value = float(timestamp % 13)
            rows.append({
                "timestamp": timestamp, "symbol": "BTC/USDT", "timeframe": "1h",
                "value": value, "category": "A" if value < 6 else "B",
                "forward_return": (value - 6) / 100,
                "target": "DOWN" if value < 4 else "UP",
            })
        return pd.DataFrame(rows)
    def test_trains_from_split_and_saves_model_and_test_report(self):
        split = split_forecast_dataset(self.dataset(), horizon=3)
        with tempfile.TemporaryDirectory() as temp:
            model_file = Path(temp) / "storage" / "model.pkl"
            report_file = Path(temp) / "reports" / "metrics.json"
            result = train_model(split, model_path=model_file, report_path=report_file, epochs=500)
            self.assertTrue(model_file.is_file())
            self.assertTrue(report_file.is_file())
            report = json.loads(report_file.read_text(encoding="utf-8"))
            self.assertEqual(report["evaluation"], "chronological_out_of_sample_test")
            self.assertEqual(report["preprocessing_fit_partition"], "train")
            self.assertEqual(report["training_rows"], len(split["train"]["features"]))
            self.assertEqual(report["metrics"]["rows"], len(split["test"]["features"]))
            self.assertIn("accuracy", report["metrics"])
            self.assertIn("log_loss", report["metrics"])
            self.assertIn("brier_score", report["metrics"])
            self.assertIn("expected_calibration_error_10_bins", report["metrics"])
            self.assertEqual(report["calibration"]["status"], "fitted")
            self.assertGreater(report["calibration"]["temperature"], 0.0)
            self.assertTrue(np.isfinite(report["metrics"]["expected_calibration_error_10_bins"]))
            self.assertEqual(
                sum(report["class_distribution"]["train"].values()),
                report["training_rows"],
            )
            self.assertEqual(
                sum(report["class_distribution"]["test"].values()),
                report["metrics"]["rows"],
            )
            self.assertEqual(
                set(report["metrics"]["class_metrics"]),
                set(report["training_classes"]),
            )
            self.assertEqual(
                sum(report["metrics"]["predicted_class_counts"].values()),
                report["metrics"]["rows"],
            )
            for class_result in report["metrics"]["class_metrics"].values():
                self.assertGreaterEqual(class_result["support"], 0)
                self.assertGreaterEqual(class_result["predicted_count"], 0)
                self.assertGreaterEqual(class_result["precision"], 0.0)
                self.assertGreaterEqual(class_result["recall"], 0.0)
                self.assertGreaterEqual(class_result["f1_score"], 0.0)
            self.assertFalse(result["live_trading"])
            model = load_model(model_file)
            probabilities = model.predict_proba(split["test"]["features"])
            self.assertEqual(probabilities.shape[0], len(split["test"]["features"]))
            np.testing.assert_allclose(probabilities.sum(axis=1), 1.0)

    def test_temperature_calibration_requires_all_training_classes(self):
        features = pd.DataFrame({"x": [0.0, 1.0, 2.0, 3.0]})
        model = ProbabilisticClassifier(epochs=50).fit(features, ["A", "A", "B", "B"])
        validation = pd.DataFrame({"x": [0.2, 2.8, 0.4, 2.6]})
        result = model.fit_temperature(validation, ["A", "B", "A", "B"])
        self.assertEqual(result["status"], "fitted")
        self.assertGreater(result["temperature"], 0.0)
        probabilities = model.predict_proba(validation)
        self.assertTrue(np.isfinite(probabilities).all())
        np.testing.assert_allclose(probabilities.sum(axis=1), 1.0)

        with self.assertRaisesRegex(ValueError, "every training class"):
            model.fit_temperature(validation, ["A", "A", "A", "A"])

    def test_missing_validation_partition_keeps_model_explicitly_uncalibrated(self):
        split = {
            "train": {
                "features": pd.DataFrame({"x": [0.0, 1.0, 2.0, 3.0]}),
                "targets": pd.DataFrame({"target": ["A", "A", "B", "B"]}),
            },
            "test": {
                "features": pd.DataFrame({"x": [0.5, 2.5]}),
                "targets": pd.DataFrame({"target": ["A", "B"]}),
            },
        }
        with tempfile.TemporaryDirectory() as temp:
            result = train_model(
                split, model_path=Path(temp) / "m.pkl",
                report_path=Path(temp) / "r.json", epochs=20,
            )
        self.assertEqual(result["calibration"]["status"], "not_available")
        self.assertEqual(result["calibration"]["temperature"], 1.0)

    def test_preprocessing_is_fit_only_on_training_rows(self):
        train = pd.DataFrame({"number": [1.0, 3.0], "kind": ["seen", "seen"]})
        model = ProbabilisticClassifier(epochs=5).fit(train, ["A", "B"])
        self.assertEqual(model.medians_["number"], 2.0)
        self.assertEqual(model.categories_["kind"], ["seen"])
        unseen = pd.DataFrame({"number": [1000.0], "kind": ["future_only"]})
        transformed = model._transform(unseen)
        self.assertEqual(transformed.shape, (1, 2))
        self.assertEqual(transformed[0, 1], 0.0)
    def test_predict_proba_returns_normalized_probabilities(self):
        features = pd.DataFrame({"x": [0, 1, 2, 3, 4, 5]})
        model = ProbabilisticClassifier(epochs=100).fit(features, ["A", "A", "A", "B", "B", "B"])
        probabilities = model.predict_proba(features)
        self.assertEqual(model.predict(features).shape, (6,))
        self.assertTrue(np.isfinite(probabilities).all())
        self.assertTrue((probabilities >= 0).all())
        np.testing.assert_allclose(probabilities.sum(axis=1), 1.0)
    def test_rejects_malformed_partitions_and_unseen_test_class(self):
        with self.assertRaises(ValueError):
            train_model({}, model_path="unused.pkl", report_path="unused.json")
        split = {
            "train": {"features": pd.DataFrame({"x": [1, 2]}), "targets": pd.DataFrame({"target": ["A", "B"]})},
            "test": {"features": pd.DataFrame({"x": [3]}), "targets": pd.DataFrame({"target": ["C"]})},
        }
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "absent from training"):
                train_model(split, model_path=Path(temp) / "m.pkl", report_path=Path(temp) / "r.json", epochs=2)
    def test_rejects_empty_or_misaligned_training_and_test_partitions(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base = {
                "train": {
                    "features": pd.DataFrame({"x": [1, 2]}),
                    "targets": pd.DataFrame({"target": ["A", "B"]}),
                },
                "test": {
                    "features": pd.DataFrame({"x": [3, 4]}),
                    "targets": pd.DataFrame({"target": ["A", "B"]}),
                },
            }
            mismatched = {
                **base,
                "test": {
                    "features": pd.DataFrame({"x": [3, 4]}),
                    "targets": pd.DataFrame({"target": ["A"]}),
                },
            }
            with self.assertRaisesRegex(ValueError, "matching row counts"):
                train_model(mismatched, model_path=root / "m.pkl", report_path=root / "r.json", epochs=2)

            empty_test = {
                **base,
                "test": {
                    "features": pd.DataFrame({"x": []}),
                    "targets": pd.DataFrame({"target": []}),
                },
            }
            with self.assertRaisesRegex(ValueError, "non-empty DataFrame"):
                train_model(empty_test, model_path=root / "m.pkl", report_path=root / "r.json", epochs=2)

    def test_rejects_invalid_optimizer_configuration(self):
        for kwargs in (
            {"learning_rate": float("nan")}, {"learning_rate": float("inf")},
            {"learning_rate": True}, {"epochs": 1.5}, {"epochs": True},
            {"epochs": 0}, {"l2": float("nan")}, {"l2": float("inf")},
            {"l2": True}, {"l2": -0.1},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                ProbabilisticClassifier(**kwargs)
    def test_rejects_single_class_training_and_feature_mismatch(self):
        features = pd.DataFrame({"x": [1, 2]})
        with self.assertRaises(ValueError):
            ProbabilisticClassifier().fit(features, ["A", "A"])
        model = ProbabilisticClassifier(epochs=2).fit(features, ["A", "B"])
        with self.assertRaisesRegex(ValueError, "feature columns/order"):
            model.predict_proba(pd.DataFrame({"other": [1]}))

if __name__ == "__main__":
    unittest.main()
