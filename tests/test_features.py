import unittest

import numpy as np
import pandas as pd

from engines.features import build_features


class FeatureEngineTests(unittest.TestCase):

    def setUp(self):
        self.start = 1764576000000
        self.interval = 15 * 60 * 1000

        rows = []
        for i in range(100):
            close = 100 + i * 0.2 + np.sin(i / 4)

            rows.append({
                "timestamp": self.start + i * self.interval,
                "open": close - 0.3,
                "high": close + 0.8,
                "low": close - 0.7,
                "close": close,
                "volume": 100 + i,
            })

        self.df = pd.DataFrame(rows)

    def test_expected_features_are_created(self):
        result = build_features(self.df, "15m")

        expected = {
            "return_1",
            "return_5",
            "return_20",
            "volatility_10",
            "volatility_20",
            "ema_10",
            "ema_20",
            "ema_50",
            "sma_20",
            "sma_50",
            "bb_upper",
            "bb_middle",
            "bb_lower",
            "macd",
            "macd_signal",
            "macd_histogram",
            "support_20",
            "resistance_20",
            "atr_14",
            "atr_pct",
            "rsi_14",
            "volume_sma_20",
            "volume_ratio_20",
            "candle_range_pct",
            "candle_body_pct",
            "upper_wick_pct",
            "lower_wick_pct",
        }

        self.assertTrue(expected.issubset(result.columns))

    def test_timestamp_and_input_rows_are_preserved(self):
        result = build_features(self.df, "15m")

        self.assertEqual(len(result), len(self.df))
        self.assertEqual(
            result["timestamp"].tolist(),
            self.df["timestamp"].tolist(),
        )

    def test_warmup_values_remain_nan(self):
        result = build_features(self.df, "15m")

        self.assertTrue(result["return_1"].iloc[0] != result["return_1"].iloc[0])
        self.assertTrue(result["return_20"].iloc[:20].isna().all())
        self.assertTrue(result["ema_50"].iloc[:49].isna().all())
        self.assertTrue(result["sma_50"].iloc[:49].isna().all())
        self.assertTrue(result["bb_upper"].iloc[:19].isna().all())
        self.assertTrue(result["support_20"].iloc[:19].isna().all())
        self.assertTrue(result["macd_signal"].iloc[:33].isna().all())
        self.assertTrue(result["atr_14"].iloc[:13].isna().all())

    def test_features_are_deterministic(self):
        first = build_features(self.df, "15m")
        second = build_features(self.df, "15m")

        pd.testing.assert_frame_equal(first, second)

    def test_future_rows_do_not_change_past_features(self):
        original = build_features(self.df, "15m")

        changed = self.df.copy()
        changed.loc[90:, "close"] *= 1.5
        changed.loc[90:, "high"] *= 1.5
        changed.loc[90:, "open"] *= 1.5

        modified = build_features(changed, "15m")

        pd.testing.assert_frame_equal(
            original.iloc[:90].reset_index(drop=True),
            modified.iloc[:90].reset_index(drop=True),
        )

    def test_unsorted_timestamps_are_rejected(self):
        invalid = self.df.iloc[::-1].reset_index(drop=True)

        with self.assertRaises(ValueError):
            build_features(invalid, "15m")

    def test_duplicate_timestamps_are_rejected(self):
        invalid = pd.concat(
            [self.df, self.df.iloc[[10]]],
            ignore_index=True,
        )

        with self.assertRaises(ValueError):
            build_features(invalid, "15m")

    def test_missing_intervals_are_rejected(self):
        invalid = self.df.drop(index=10).reset_index(drop=True)

        with self.assertRaisesRegex(ValueError, "missing candle"):
            build_features(invalid, "15m")

    def test_invalid_timeframe_is_rejected(self):
        with self.assertRaises(ValueError):
            build_features(self.df, "5m")

    def test_unhashable_timeframe_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unsupported timeframe"):
            build_features(self.df, ["15m"])

    def test_boolean_values_are_rejected_in_all_ohlcv_columns(self):
        for column in ("timestamp", "open", "high", "low", "close", "volume"):
            with self.subTest(column=column):
                invalid = self.df.astype(object).copy()
                invalid.loc[10, column] = True
                with self.assertRaisesRegex(ValueError, "Boolean values"):
                    build_features(invalid, "15m")

    def test_invalid_prices_are_rejected(self):
        invalid = self.df.copy()
        invalid.loc[10, "low"] = invalid.loc[10, "high"] + 1

        with self.assertRaises(ValueError):
            build_features(invalid, "15m")

    def test_duplicate_input_columns_are_rejected(self):
        invalid = pd.concat([self.df, self.df[["close"]]], axis=1)
        with self.assertRaisesRegex(ValueError, "columns must be unique"):
            build_features(invalid, "15m")

    def test_duplicate_dataframe_index_is_rejected(self):
        invalid = self.df.copy()
        invalid.index = [0] * len(invalid)
        with self.assertRaisesRegex(ValueError, "index must be unique"):
            build_features(invalid, "15m")

    def test_rejects_timestamp_above_int64_range(self):
        invalid = self.df.astype({"timestamp": "object"})
        invalid.loc[0, "timestamp"] = "9223372036854775808"
        with self.assertRaisesRegex(ValueError, "int64 range"):
            build_features(invalid, "15m")

    def test_accepts_aligned_max_int64_timestamp(self):
        invalid = self.df.copy()
        invalid["timestamp"] = [
            9223372036854000000 - (99 - i) * self.interval
            for i in range(100)
        ]
        result = build_features(invalid, "15m")
        self.assertEqual(result["timestamp"].iloc[-1], 9223372036854000000)

    def test_rejects_overflow_in_calculated_features(self):
        invalid = self.df.copy()
        invalid.loc[10, ["open", "high", "low", "close"]] = [
            1e-308, 1.2e-308, 0.8e-308, 1e-308
        ]
        invalid.loc[11, ["open", "high", "low", "close"]] = [
            9e307, 1.2e308, 8e307, 1e308
        ]
        with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
            with self.assertRaisesRegex(ValueError, "non-finite values"):
                build_features(invalid, "15m")

    def test_zero_volume_window_has_zero_activity_ratio(self):
        invalid = self.df.copy()
        invalid["volume"] = 0
        result = build_features(invalid, "15m")
        self.assertTrue(result["volume_ratio_20"].iloc[:19].isna().all())
        self.assertTrue((result["volume_ratio_20"].iloc[19:] == 0).all())


if __name__ == "__main__":
    unittest.main()
