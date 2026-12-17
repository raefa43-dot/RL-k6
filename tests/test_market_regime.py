import unittest

import numpy as np
import pandas as pd

from engines.market_regime import classify_market


class MarketRegimeTests(unittest.TestCase):

    def make_features(self, count=100):
        return pd.DataFrame({
            "timestamp": 1764576000000
            + np.arange(count) * 900000,
            "ema_spread_10_20": np.full(count, 0.003),
            "close_to_ema_50": np.full(count, 0.02),
            "atr_pct": np.full(count, 0.01),
        })

    def test_accepts_numpy_integer_window_settings(self):
        result = classify_market(
            self.make_features(),
            window=np.int64(80),
            min_periods=np.int64(60),
        )

        self.assertEqual(result["trend_regime"].iloc[-1], "UPTREND")

    def test_uptrend_is_detected(self):
        result = classify_market(self.make_features())

        self.assertEqual(result["trend_regime"].iloc[-1], "UPTREND")
        self.assertEqual(result["volatility_regime"].iloc[-1], "NORMAL")
        self.assertEqual(result["market_regime"].iloc[-1], "UPTREND")

    def test_downtrend_is_detected(self):
        df = self.make_features()
        df["ema_spread_10_20"] = -0.003
        df["close_to_ema_50"] = -0.02

        result = classify_market(df)

        self.assertEqual(result["trend_regime"].iloc[-1], "DOWNTREND")

    def test_range_is_detected(self):
        df = self.make_features()
        df["ema_spread_10_20"] = 0.0001
        df["close_to_ema_50"] = 0.0002

        result = classify_market(df)

        self.assertEqual(result["trend_regime"].iloc[-1], "RANGE")

    def test_high_volatility_is_detected(self):
        df = self.make_features()
        df.loc[99, "atr_pct"] = 0.05

        result = classify_market(df)

        self.assertEqual(result["volatility_regime"].iloc[-1], "HIGH")
        self.assertEqual(result["market_regime"].iloc[-1], "HIGH_VOLATILITY")

    def test_low_volatility_is_detected(self):
        df = self.make_features()
        df.loc[99, "atr_pct"] = 0.001

        result = classify_market(df)

        self.assertEqual(result["volatility_regime"].iloc[-1], "LOW")
        self.assertEqual(result["market_regime"].iloc[-1], "LOW_VOLATILITY")

    def test_warmup_is_explicit(self):
        result = classify_market(self.make_features(59))

        self.assertTrue(
            (result["market_regime"] == "INSUFFICIENT_DATA").all()
        )

    def test_future_rows_do_not_change_past_classifications(self):
        df = self.make_features(250)
        original = classify_market(df)

        changed = df.copy()
        changed.loc[200:, "atr_pct"] = 0.08
        changed.loc[200:, "ema_spread_10_20"] = -0.02
        changed.loc[200:, "close_to_ema_50"] = -0.05

        modified = classify_market(changed)

        columns = [
            "trend_threshold",
            "volatility_low_threshold",
            "volatility_high_threshold",
            "trend_regime",
            "volatility_regime",
            "market_regime",
        ]

        pd.testing.assert_frame_equal(
            original.loc[:199, columns].reset_index(drop=True),
            modified.loc[:199, columns].reset_index(drop=True),
        )

    def test_duplicate_feature_columns_are_rejected(self):
        df = self.make_features()
        df["atr_pct_duplicate"] = df["atr_pct"]
        df = df.rename(columns={"atr_pct_duplicate": "atr_pct"})

        with self.assertRaisesRegex(ValueError, "columns must be unique"):
            classify_market(df)

    def test_missing_feature_is_rejected(self):
        df = self.make_features().drop(columns=["atr_pct"])

        with self.assertRaises(ValueError):
            classify_market(df)

    def test_invalid_timestamps_are_rejected(self):
        df = self.make_features()
        df.loc[10, "timestamp"] = df.loc[9, "timestamp"]

        with self.assertRaisesRegex(ValueError, "strictly increasing"):
            classify_market(df)

    def test_invalid_atr_is_rejected(self):
        df = self.make_features()
        df.loc[20, "atr_pct"] = -0.01

        with self.assertRaises(ValueError):
            classify_market(df)


    def test_rejects_fractional_or_negative_timestamps(self):
        for timestamp in (-1, 1.5):
            with self.subTest(timestamp=timestamp):
                df = self.make_features()
                df["timestamp"] = df["timestamp"].astype(float)
                df.loc[1, "timestamp"] = timestamp
                with self.assertRaisesRegex(ValueError, "non-negative integers"):
                    classify_market(df)

    def test_rejects_non_numeric_feature_text(self):
        df = self.make_features()
        df["atr_pct"] = df["atr_pct"].astype(object)
        df.loc[80, "atr_pct"] = "not-a-number"
        with self.assertRaisesRegex(ValueError, "must be numeric"):
            classify_market(df)


    def test_rejects_boolean_timestamps_and_regime_features(self):
        for column in (
            "timestamp",
            "ema_spread_10_20",
            "close_to_ema_50",
            "atr_pct",
        ):
            with self.subTest(column=column):
                df = self.make_features()
                df[column] = df[column].astype(object)
                df.loc[10, column] = True
                with self.assertRaisesRegex(ValueError, "Boolean values"):
                    classify_market(df)


if __name__ == "__main__":
    unittest.main()
