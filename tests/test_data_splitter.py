import unittest
import pandas as pd
from engines.data_splitter import split_forecast_dataset

class DataSplitterTests(unittest.TestCase):
    def dataset(self, timestamps=range(100)):
        rows = []
        for timestamp in timestamps:
            for symbol in ("BTC/USDT", "ETH/USDT"):
                rows.append({
                    "timestamp": timestamp, "symbol": symbol, "timeframe": "1h",
                    "feature": timestamp / 10, "trend_regime": "UPTREND",
                    "forward_return": timestamp + 0.01, "target": "UP",
                })
        return pd.DataFrame(rows)
    def test_splits_chronologically_and_separates_features_from_targets(self):
        result = split_forecast_dataset(self.dataset(), horizon=4)
        train, validation, test = result["train"], result["validation"], result["test"]
        self.assertEqual(result["feature_columns"], ["feature", "trend_regime"])
        self.assertEqual(result["target_columns"], ["forward_return", "target"])
        self.assertNotIn("target", train["features"].columns)
        self.assertNotIn("timestamp", train["features"].columns)
        self.assertEqual(list(train["targets"].columns), ["forward_return", "target"])
        self.assertLess(train["data"]["timestamp"].max(), validation["data"]["timestamp"].min())
        self.assertLess(validation["data"]["timestamp"].max(), test["data"]["timestamp"].min())
        self.assertEqual(len(result["purged_timestamps"]["train_validation"]), 4)
        self.assertEqual(len(result["purged_timestamps"]["validation_test"]), 4)
    def test_pooled_timestamps_are_never_split_across_partitions(self):
        result = split_forecast_dataset(self.dataset(), horizon=3)
        memberships = [set(result[key]["data"]["timestamp"]) for key in ("train", "validation", "test")]
        self.assertFalse(memberships[0] & memberships[1])
        self.assertFalse(memberships[0] & memberships[2])
        self.assertFalse(memberships[1] & memberships[2])
    def test_custom_target_columns(self):
        data = self.dataset().rename(columns={"forward_return": "future_value"})
        result = split_forecast_dataset(data, horizon=2, target_columns=["future_value", "target"])
        self.assertEqual(result["target_columns"], ["future_value", "target"])
        self.assertNotIn("future_value", result["train"]["features"].columns)
    def test_custom_targets_never_expose_known_forward_looking_columns(self):
        data = self.dataset().assign(future_close=123.0, target_threshold=0.01, forward_extra=0.02)
        result = split_forecast_dataset(data, horizon=2, target_columns=["target"])
        features = result["train"]["features"].columns
        for column in ("forward_return", "future_close", "target_threshold", "forward_extra"):
            self.assertNotIn(column, features)
    def test_rejects_bad_input(self):
        with self.assertRaises(TypeError):
            split_forecast_dataset([], horizon=2)
        with self.assertRaises(ValueError):
            split_forecast_dataset(self.dataset(), horizon=0)
        with self.assertRaises(ValueError):
            split_forecast_dataset(self.dataset().drop(columns="timestamp"), horizon=2)
        with self.assertRaises(ValueError):
            split_forecast_dataset(self.dataset(), horizon=2, train_size=0.6, validation_size=0.2, test_size=0.3)
        with self.assertRaises(ValueError):
            split_forecast_dataset(self.dataset(range(8)), horizon=3)

if __name__ == "__main__":
    unittest.main()
