import unittest
from unittest.mock import patch

import pandas as pd

from engines import forecast_dataset as fd


class ForecastDatasetTests(unittest.TestCase):

    def make_candles(self, timestamps):
        data = {"timestamp": timestamps}

        for column in fd.NUMERIC_FEATURES:
            data[column] = [0.01] * len(timestamps)

        return pd.DataFrame(data)

    def fake_classify(self, features):
        result = features.copy()
        result["trend_regime"] = "RANGE"
        result["volatility_regime"] = "NORMAL"
        return result

    def fake_targets(self, features, **kwargs):
        result = features.copy()
        result["forward_return"] = 0.01
        result["target"] = "UP"
        result["future_close"] = 999999
        result["target_threshold"] = 0.003
        return result

    def run_with_symbols(self, symbol_timestamps):
        def load(symbol, timeframe):
            return self.make_candles(symbol_timestamps[symbol])

        with (
            patch.object(fd, "load_candles", side_effect=load),
            patch.object(fd, "build_features", side_effect=lambda df, tf: df),
            patch.object(fd, "classify_market", side_effect=self.fake_classify),
            patch.object(fd, "build_forecast_targets", side_effect=self.fake_targets),
        ):
            return fd.build_forecast_dataset(
                timeframe="15m",
                symbols=list(symbol_timestamps),
            )

    def test_aligns_symbols_on_common_timestamps(self):
        result = self.run_with_symbols({
            "BTC/USDT": [100, 200, 300],
            "ETH/USDT": [200, 300, 400],
        })

        self.assertEqual(len(result), 4)
        self.assertEqual(result["timestamp"].nunique(), 2)
        self.assertEqual(
            set(result["timestamp"]),
            {200, 300},
        )
        self.assertEqual(
            result.groupby("symbol")["timestamp"].nunique().to_dict(),
            {"BTC/USDT": 2, "ETH/USDT": 2},
        )

    def test_future_columns_are_not_in_output(self):
        result = self.run_with_symbols({
            "BTC/USDT": [100, 200],
        })

        self.assertNotIn("future_close", result.columns)
        self.assertNotIn("target_threshold", result.columns)
        self.assertIn("forward_return", result.columns)
        self.assertIn("target", result.columns)

    def test_output_has_no_missing_values(self):
        result = self.run_with_symbols({
            "BTC/USDT": [100, 200],
        })

        self.assertEqual(int(result.isna().sum().sum()), 0)

    def test_non_finite_numeric_features_are_excluded(self):
        timestamps = [100, 200, 300]

        def features_with_infinity(df, timeframe):
            result = df.copy()
            result.loc[result["timestamp"] == 200, "return_1"] = float("inf")
            return result

        with (
            patch.object(fd, "load_candles", return_value=self.make_candles(timestamps)),
            patch.object(fd, "build_features", side_effect=features_with_infinity),
            patch.object(fd, "classify_market", side_effect=self.fake_classify),
            patch.object(fd, "build_forecast_targets", side_effect=self.fake_targets),
        ):
            result = fd.build_forecast_dataset(
                timeframe="15m", symbols=["BTC/USDT"]
            )

        self.assertEqual(set(result["timestamp"]), {100, 300})
        self.assertTrue(result.replace([float("inf"), float("-inf")], pd.NA).notna().all().all())

    def test_duplicate_symbols_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate symbols"):
            fd.build_forecast_dataset(
                timeframe="15m",
                symbols=["BTC/USDT", "BTC/USDT"],
            )

    def test_empty_symbols_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "At least one symbol"):
            fd.build_forecast_dataset(
                timeframe="15m",
                symbols=[],
            )

    def test_no_common_timestamps_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "no common valid timestamps"):
            self.run_with_symbols({
                "BTC/USDT": [100, 200],
                "ETH/USDT": [300, 400],
            })


    def test_open_candle_is_excluded(self):
        import time

        interval = 900000
        current_open = (int(time.time() * 1000) // interval) * interval
        timestamps = [
            current_open - 3 * interval,
            current_open - 2 * interval,
            current_open - interval,
            current_open,
        ]

        received_timestamps = []

        def capture_features(df, timeframe):
            received_timestamps.extend(df["timestamp"].tolist())
            return df

        with (
            patch.object(
                fd, "load_candles",
                return_value=self.make_candles(timestamps),
            ),
            patch.object(fd, "build_features", side_effect=capture_features),
            patch.object(fd, "classify_market", side_effect=self.fake_classify),
            patch.object(fd, "build_forecast_targets", side_effect=self.fake_targets),
        ):
            fd.build_forecast_dataset(
                timeframe="15m",
                symbols=["BTC/USDT"],
            )

        self.assertEqual(received_timestamps, timestamps[:-1])


    def test_single_symbol_string_is_treated_as_one_symbol(self):
        timestamps = [100, 200]
        with (
            patch.object(fd, "load_candles", return_value=self.make_candles(timestamps)),
            patch.object(fd, "build_features", side_effect=lambda df, tf: df),
            patch.object(fd, "classify_market", side_effect=self.fake_classify),
            patch.object(fd, "build_forecast_targets", side_effect=self.fake_targets),
        ):
            result = fd.build_forecast_dataset(
                timeframe="15m",
                symbols="BTC/USDT",
            )
        self.assertEqual(set(result["symbol"]), {"BTC/USDT"})

    def test_unsupported_timeframe_is_rejected_before_loading(self):
        with self.assertRaisesRegex(ValueError, "Unsupported timeframe"):
            fd.build_forecast_dataset(timeframe="5m", symbols=["BTC/USDT"])

    def test_invalid_target_class_is_rejected(self):
        def invalid_targets(features, **kwargs):
            result = features.copy()
            result["forward_return"] = 0.01
            result["target"] = "BUY"
            return result

        with (
            patch.object(fd, "load_candles", return_value=self.make_candles([100, 200])),
            patch.object(fd, "build_features", side_effect=lambda df, tf: df),
            patch.object(fd, "classify_market", side_effect=self.fake_classify),
            patch.object(fd, "build_forecast_targets", side_effect=invalid_targets),
        ):
            with self.assertRaisesRegex(ValueError, "unsupported forecast targets"):
                fd.build_forecast_dataset(timeframe="15m", symbols=["BTC/USDT"])


    def test_boolean_timestamps_are_rejected(self):
        with (
            patch.object(fd, "load_candles", return_value=self.make_candles([True, False])),
            patch.object(fd, "build_features", side_effect=lambda df, tf: df),
            patch.object(fd, "classify_market", side_effect=self.fake_classify),
            patch.object(fd, "build_forecast_targets", side_effect=self.fake_targets),
        ):
            with self.assertRaisesRegex(ValueError, "invalid timestamps"):
                fd.build_forecast_dataset(timeframe="15m", symbols=["BTC/USDT"])

    def test_fractional_timestamps_are_rejected(self):
        with (
            patch.object(fd, "load_candles", return_value=self.make_candles([100.5, 200.5])),
            patch.object(fd, "build_features", side_effect=lambda df, tf: df),
            patch.object(fd, "classify_market", side_effect=self.fake_classify),
            patch.object(fd, "build_forecast_targets", side_effect=self.fake_targets),
        ):
            with self.assertRaisesRegex(ValueError, "invalid timestamps"):
                fd.build_forecast_dataset(timeframe="15m", symbols=["BTC/USDT"])

    def test_max_int64_timestamp_is_accepted(self):
        with (
            patch.object(fd, "load_candles", return_value=self.make_candles([100, 2**63 - 1])),
            patch.object(fd, "filter_closed_candles", side_effect=lambda df, tf: df),
            patch.object(fd, "build_features", side_effect=lambda df, tf: df),
            patch.object(fd, "classify_market", side_effect=self.fake_classify),
            patch.object(fd, "build_forecast_targets", side_effect=self.fake_targets),
        ):
            result = fd.build_forecast_dataset(timeframe="15m", symbols=["BTC/USDT"])

        self.assertEqual(int(result["timestamp"].iloc[-1]), 2**63 - 1)

    def test_timestamp_int64_overflow_is_rejected(self):
        with (
            patch.object(fd, "load_candles", return_value=self.make_candles([100, 2**63])),
            patch.object(fd, "filter_closed_candles", side_effect=lambda df, tf: df),
            patch.object(fd, "build_features", side_effect=lambda df, tf: df),
            patch.object(fd, "classify_market", side_effect=self.fake_classify),
            patch.object(fd, "build_forecast_targets", side_effect=self.fake_targets),
        ):
            with self.assertRaisesRegex(ValueError, "invalid timestamps"):
                fd.build_forecast_dataset(timeframe="15m", symbols=["BTC/USDT"])

    def test_duplicate_pipeline_columns_are_rejected(self):
        def duplicate_columns(features, **kwargs):
            result = self.fake_targets(features, **kwargs)
            return pd.concat([result, result[["return_1"]]], axis=1)

        with (
            patch.object(fd, "load_candles", return_value=self.make_candles([100, 200])),
            patch.object(fd, "build_features", side_effect=lambda df, tf: df),
            patch.object(fd, "classify_market", side_effect=self.fake_classify),
            patch.object(fd, "build_forecast_targets", side_effect=duplicate_columns),
        ):
            with self.assertRaisesRegex(ValueError, "duplicate dataset columns"):
                fd.build_forecast_dataset(timeframe="15m", symbols=["BTC/USDT"])


if __name__ == "__main__":
    unittest.main()
