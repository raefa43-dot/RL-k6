import unittest
import numpy as np
import pandas as pd
from engines.market_signal import attach_forecast_predictions, generate_market_signal

class MarketSignalTests(unittest.TestCase):
    def make_features(self, count=5):
        return pd.DataFrame({
            "timestamp": 1764576000000 + np.arange(count) * 900000,
            "ema_spread_10_20": [0.012] * count,
            "close_to_ema_50": [0.025] * count,
            "atr_pct": [0.01] * count,
            "return_5": [0.025] * count,
            "return_20": [0.05] * count,
            "rsi_14": [68.0] * count,
            "volume_ratio_20": [1.5] * count,
            "candle_body_pct": [0.012] * count,
            "trend_regime": ["UPTREND"] * count,
            "volatility_regime": ["NORMAL"] * count,
        })
    def test_bullish_conditions_produce_bullish_signal(self):
        result = generate_market_signal(self.make_features())
        self.assertEqual(result["market_signal"].iloc[-1], "BULLISH")
        self.assertGreater(result["signal_score"].iloc[-1], 0)
        self.assertIn(result["signal_strength"].iloc[-1], ["MODERATE", "STRONG"])
    def test_bearish_conditions_produce_bearish_signal(self):
        data = self.make_features()
        for column in ("ema_spread_10_20", "close_to_ema_50", "return_5", "return_20", "candle_body_pct"):
            data[column] *= -1
        data["rsi_14"] = 32.0
        data["trend_regime"] = "DOWNTREND"
        result = generate_market_signal(data)
        self.assertEqual(result["market_signal"].iloc[-1], "BEARISH")
        self.assertLess(result["signal_score"].iloc[-1], 0)
    def test_balanced_conditions_produce_neutral_signal(self):
        data = self.make_features()
        for column in ("ema_spread_10_20", "close_to_ema_50", "return_5", "return_20", "candle_body_pct"):
            data[column] = 0.0
        data["rsi_14"] = 50.0
        data["trend_regime"] = "RANGE"
        data["volatility_regime"] = "NORMAL"
        result = generate_market_signal(data)
        self.assertEqual(result["market_signal"].iloc[-1], "NEUTRAL")
        self.assertAlmostEqual(result["signal_score"].iloc[-1], 0.0)
    def test_warmup_rows_are_explicitly_unavailable(self):
        data = self.make_features(3)
        data.loc[0, "rsi_14"] = np.nan
        result = generate_market_signal(data)
        self.assertEqual(result.loc[0, "signal_status"], "INSUFFICIENT_DATA")
        self.assertEqual(result.loc[0, "market_signal"], "INSUFFICIENT_DATA")
        self.assertTrue(np.isnan(result.loc[0, "signal_score"]))
        self.assertEqual(result.loc[1, "signal_status"], "OK")
    def test_future_rows_do_not_change_past_signals(self):
        data = self.make_features(10)
        original = generate_market_signal(data)
        changed = data.copy()
        changed.loc[7:, "ema_spread_10_20"] *= -10
        changed.loc[7:, "return_20"] *= -10
        changed.loc[7:, "rsi_14"] = 5
        modified = generate_market_signal(changed)
        columns = ["signal_status", "market_signal", "signal_score", "signal_strength", "signal_reasons"]
        pd.testing.assert_frame_equal(original.loc[:6, columns].reset_index(drop=True),
                                      modified.loc[:6, columns].reset_index(drop=True))
    def test_input_is_not_modified(self):
        data = self.make_features()
        original = data.copy(deep=True)
        generate_market_signal(data)
        pd.testing.assert_frame_equal(data, original)
    def test_duplicate_timestamps_are_rejected(self):
        data = self.make_features()
        data.loc[2, "timestamp"] = data.loc[1, "timestamp"]
        with self.assertRaisesRegex(ValueError, "strictly increasing"):
            generate_market_signal(data)
    def test_infinite_features_are_rejected(self):
        data = self.make_features()
        data.loc[2, "return_5"] = np.inf
        with self.assertRaisesRegex(ValueError, "infinity"):
            generate_market_signal(data)

    def test_boolean_numeric_inputs_and_duplicate_schema_are_rejected(self):
        data = self.make_features()
        data["rsi_14"] = data["rsi_14"].astype(object)
        data.loc[1, "rsi_14"] = True
        with self.assertRaisesRegex(ValueError, "Boolean values"):
            generate_market_signal(data)

        data = self.make_features()
        data["ema_duplicate"] = data["ema_spread_10_20"]
        data = data.rename(columns={"ema_duplicate": "ema_spread_10_20"})
        with self.assertRaisesRegex(ValueError, "columns must be unique"):
            generate_market_signal(data)

    def test_duplicate_index_is_rejected(self):
        data = self.make_features()
        data.index = [0] * len(data)
        with self.assertRaisesRegex(ValueError, "index must be unique"):
            generate_market_signal(data)
    def test_missing_columns_are_rejected(self):
        data = self.make_features().drop(columns=["rsi_14"])
        with self.assertRaisesRegex(ValueError, "Missing features"):
            generate_market_signal(data)


    def test_attaches_ml_forecasts_with_timestamp_and_probability_columns(self):
        class ForecastModel:
            feature_columns_ = ["ema_spread_10_20", "close_to_ema_50"]
            classes_ = ["DOWN", "UP"]

            def predict_proba(self, features):
                return np.tile([0.2, 0.8], (len(features), 1))

        data = self.make_features()
        original = data.copy(deep=True)
        result = attach_forecast_predictions(data, ForecastModel())

        self.assertEqual(result["timestamp"].tolist(), data["timestamp"].tolist())
        self.assertEqual(result["forecast"].tolist(), ["UP"] * len(data))
        self.assertEqual(result["forecast_action"].tolist(), ["PREDICT"] * len(data))
        self.assertIn("probability_UP", result.columns)
        self.assertFalse(result["live_trading"].any())
        pd.testing.assert_frame_equal(data, original)

    def test_ml_forecast_abstention_is_preserved_in_market_analysis(self):
        class UncertainModel:
            feature_columns_ = ["ema_spread_10_20", "close_to_ema_50"]
            classes_ = ["DOWN", "UP"]

            def predict_proba(self, features):
                return np.tile([0.49, 0.51], (len(features), 1))

        result = attach_forecast_predictions(
            self.make_features(), UncertainModel(), min_confidence=0.6
        )
        self.assertEqual(result["forecast_action"].tolist(), ["ABSTAIN"] * 5)
        self.assertEqual(result["forecast_status"].tolist(), ["LOW_CONFIDENCE"] * 5)

    def test_rejects_forecast_model_with_missing_market_features(self):
        class IncompatibleModel:
            feature_columns_ = ["feature_not_available"]
            classes_ = ["DOWN", "UP"]

            def predict_proba(self, features):
                return np.tile([0.2, 0.8], (len(features), 1))

        with self.assertRaisesRegex(ValueError, "features are missing"):
            attach_forecast_predictions(self.make_features(), IncompatibleModel())


if __name__ == "__main__":
    unittest.main()
