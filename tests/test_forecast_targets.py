import unittest

import numpy as np
import pandas as pd

from engines.forecast_targets import build_forecast_targets


class ForecastTargetsTests(unittest.TestCase):
    def make_data(self, closes):
        return pd.DataFrame({
            "timestamp": np.arange(len(closes)) * 900000,
            "close": closes,
            "feature_example": np.arange(len(closes)),
        })

    def test_creates_up_down_and_neutral_labels(self):
        data = self.make_data([100, 100, 100, 100, 100, 101, 99, 100])
        result = build_forecast_targets(
            data, horizon=1, fee_rate=0.001, slippage_rate=0.0005
        )
        self.assertEqual(result.loc[0, "target"], "NEUTRAL")
        self.assertEqual(result.loc[1, "target"], "NEUTRAL")
        self.assertEqual(result.loc[2, "target"], "NEUTRAL")
        self.assertEqual(result.loc[3, "target"], "NEUTRAL")
        self.assertEqual(result.loc[4, "target"], "UP")
        self.assertEqual(result.loc[5, "target"], "DOWN")
        self.assertEqual(result.loc[6, "target"], "UP")
        self.assertTrue(pd.isna(result.loc[7, "target"]))

    def test_uses_configured_horizon_by_default(self):
        data = self.make_data([100] * 25)
        result = build_forecast_targets(data)
        self.assertEqual(result["target"].notna().sum(), 5)

    def test_preserves_input_and_features(self):
        data = self.make_data([100, 101, 102, 103])
        original = data.copy(deep=True)
        result = build_forecast_targets(data, horizon=1)
        pd.testing.assert_frame_equal(data, original)
        self.assertIn("feature_example", result.columns)

    def test_future_close_is_aligned_to_horizon(self):
        data = self.make_data([100, 101, 102, 103, 104])
        result = build_forecast_targets(data, horizon=2)
        self.assertEqual(result.loc[0, "future_close"], 102)
        self.assertEqual(result.loc[1, "future_close"], 103)
        self.assertTrue(pd.isna(result.loc[3, "future_close"]))

    def test_rejects_missing_columns(self):
        with self.assertRaises(ValueError):
            build_forecast_targets(pd.DataFrame({"close": [1, 2]}))

    def test_rejects_invalid_horizon(self):
        data = self.make_data([100, 101, 102])
        for value in (0, -1, True, 1.5):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    build_forecast_targets(data, horizon=value)

    def test_rejects_invalid_prices(self):
        for closes in ([100, 0, 101], [100, np.nan, 101], [100, np.inf, 101]):
            with self.subTest(closes=closes):
                with self.assertRaises(ValueError):
                    build_forecast_targets(self.make_data(closes), horizon=1)

    def test_accepts_max_int64_timestamp(self):
        data = self.make_data([100, 101, 102])
        data["timestamp"] = [0, 1, 2**63 - 1]
        result = build_forecast_targets(data, horizon=1)
        self.assertEqual(int(result["timestamp"].iloc[-1]), 2**63 - 1)

    def test_rejects_timestamp_above_int64_range(self):
        data = self.make_data([100, 101, 102])
        data["timestamp"] = [0, 1, 2**63]
        with self.assertRaisesRegex(ValueError, "int64 range"):
            build_forecast_targets(data, horizon=1)

    def test_rejects_duplicate_columns(self):
        data = self.make_data([100, 101, 102])
        data = pd.concat([data, data[["close"]]], axis=1)
        with self.assertRaisesRegex(ValueError, "columns must be unique"):
            build_forecast_targets(data, horizon=1)

    def test_rejects_duplicate_or_unsorted_timestamps(self):
        data = self.make_data([100, 101, 102])
        data.loc[2, "timestamp"] = data.loc[1, "timestamp"]
        with self.assertRaises(ValueError):
            build_forecast_targets(data, horizon=1)

    def test_rejects_invalid_costs(self):
        data = self.make_data([100, 101, 102])
        with self.assertRaises(ValueError):
            build_forecast_targets(data, horizon=1, fee_rate=-0.1)
        with self.assertRaises(ValueError):
            build_forecast_targets(data, horizon=1, fee_rate=0.6)

    def test_cost_threshold_matches_round_trip_assumptions(self):
        data = self.make_data([100, 101, 102])
        result = build_forecast_targets(
            data, horizon=1, fee_rate=0.001, slippage_rate=0.0005
        )
        self.assertAlmostEqual(result.loc[0, "target_threshold"], 0.003)


    def test_rejects_non_numeric_and_boolean_costs(self):
        data = self.make_data([100, 101, 102])
        for value in ("bad", None, True):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    build_forecast_targets(data, horizon=1, fee_rate=value)

    def test_rejects_negative_or_fractional_timestamps(self):
        for timestamp in (-1, 1.5):
            with self.subTest(timestamp=timestamp):
                data = self.make_data([100, 101, 102])
                data["timestamp"] = data["timestamp"].astype(float)
                data.loc[1, "timestamp"] = timestamp
                with self.assertRaisesRegex(ValueError, "non-negative integers"):
                    build_forecast_targets(data, horizon=1)

    def test_rejects_boolean_timestamps_and_close_prices(self):
        data = self.make_data([100, 101, 102])
        data["timestamp"] = data["timestamp"].astype(object)
        data.loc[1, "timestamp"] = True
        with self.assertRaisesRegex(ValueError, "timestamps must be non-negative integers"):
            build_forecast_targets(data, horizon=1)

        data = self.make_data([100, 101, 102])
        data["close"] = data["close"].astype(object)
        data.loc[1, "close"] = True
        with self.assertRaisesRegex(ValueError, "close prices must be finite and positive"):
            build_forecast_targets(data, horizon=1)


    def test_rejects_empty_features(self):
        data = pd.DataFrame(columns=["timestamp", "close"])
        with self.assertRaisesRegex(ValueError, "at least one row"):
            build_forecast_targets(data, horizon=1)

    def test_rejects_non_finite_forward_return_overflow(self):
        data = self.make_data([1e-308, 1e308])
        with self.assertRaisesRegex(ValueError, "forward returns must be finite"):
            build_forecast_targets(data, horizon=1)

if __name__ == "__main__":
    unittest.main()
