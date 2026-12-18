import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
import pandas as pd
from engines.data_splitter import split_forecast_dataset
from engines.model_trainer import ProbabilisticClassifier, load_model, train_model
from engines.forecast_inference import load_forecast_model, predict_forecast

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
            self.assertEqual(report["report_schema_version"], 2)
            self.assertEqual(report["training_metrics"]["rows"], len(split["train"]["features"]))
            self.assertEqual(report["validation_metrics"]["rows"], len(split["validation"]["features"]))
            self.assertEqual(report["test_metrics"], report["metrics"])
            self.assertEqual(report["metric_definitions"]["training_metrics"], "in_sample_diagnostic")
            self.assertEqual(report["class_counts"]["train"], {"DOWN": 36, "UP": 73})
            self.assertIn("accuracy", report["metrics"])
            self.assertIn("log_loss", report["metrics"])
            self.assertIn("brier_score", report["metrics"])
            self.assertFalse(result["live_trading"])
            model = load_model(model_file)
            probabilities = model.predict_proba(split["test"]["features"])
            self.assertEqual(probabilities.shape[0], len(split["test"]["features"]))
            np.testing.assert_allclose(probabilities.sum(axis=1), 1.0)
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

    def test_validation_partition_drives_early_stopping_and_report(self):
        data = self.dataset(240)
        split = split_forecast_dataset(data, horizon=3)
        with tempfile.TemporaryDirectory() as temp:
            result = train_model(
                split,
                model_path=Path(temp) / "model.pkl",
                report_path=Path(temp) / "report.json",
                epochs=500,
                patience=8,
            )
            self.assertTrue(result["early_stopping"])
            self.assertGreaterEqual(result["epochs_trained"], 1)
            self.assertLessEqual(result["epochs_trained"], 500)
            self.assertEqual(result["validation_metrics"]["rows"], len(split["validation"]["features"]))
            self.assertEqual(result["test_metrics"]["rows"], len(split["test"]["features"]))
            report = json.loads((Path(temp) / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["metrics"], report["test_metrics"])
            self.assertEqual(report["training_metrics"]["rows"], len(split["train"]["features"]))
            self.assertEqual(report["class_counts"]["validation"], {
                name: int((split["validation"]["targets"]["target"] == name).sum())
                for name in sorted(split["validation"]["targets"]["target"].unique())
            })
            self.assertEqual(report["preprocessing_fit_partition"], "train")


    def test_end_to_end_train_save_load_and_forecast_inference(self):
        split = split_forecast_dataset(self.dataset(240), horizon=3)
        with tempfile.TemporaryDirectory() as temp:
            model_path = Path(temp) / "forecast.pkl"
            report_path = Path(temp) / "report.json"
            train_model(
                split,
                model_path=model_path,
                report_path=report_path,
                epochs=300,
                patience=12,
            )
            loaded = load_forecast_model(model_path)
            forecast = predict_forecast(
                loaded,
                split["test"]["features"],
                min_confidence=0.0,
            )
            self.assertEqual(len(forecast), len(split["test"]["features"]))
            self.assertTrue(forecast["forecast"].isin(loaded.classes_).all())
            self.assertTrue(np.isfinite(forecast["forecast_confidence"]).all())
            self.assertTrue(forecast["forecast_confidence"].between(0.0, 1.0).all())
            self.assertTrue(forecast["forecast_action"].eq("PREDICT").all())
            self.assertFalse(forecast["live_trading"].any())

    def test_rejects_misaligned_partition_features_and_targets(self):
        split = split_forecast_dataset(self.dataset(), horizon=3)
        split["test"]["targets"] = split["test"]["targets"].iloc[:-1].copy()
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "test features and targets must be aligned"):
                train_model(
                    split,
                    model_path=Path(temp) / "model.pkl",
                    report_path=Path(temp) / "report.json",
                    epochs=3,
                )

    def test_rejects_validation_class_not_seen_during_training(self):
        model = ProbabilisticClassifier(epochs=3)
        train = pd.DataFrame({"x": [0.0, 1.0]})
        validation = pd.DataFrame({"x": [2.0]})
        with self.assertRaisesRegex(ValueError, "validation target classes absent"):
            model.fit(train, ["A", "B"], validation_data=(validation, ["C"]))

    def test_rejects_invalid_early_stopping_configuration(self):
        for kwargs in (
            {"patience": 0}, {"patience": True}, {"min_delta": -0.1},
            {"min_delta": float("nan")}, {"min_delta": True},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                ProbabilisticClassifier(**kwargs)

if __name__ == "__main__":
    unittest.main()
