import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from engines.market_signal import analyze_market
from data.run_market import _market_result


def sample_candles(count=180):
    base = (1_700_000_000_000 // 900_000) * 900_000
    timestamps = np.arange(count, dtype=np.int64) * 900_000 + base
    close = 100.0 + np.arange(count) * 0.15 + np.sin(np.arange(count) / 5.0)
    return pd.DataFrame({
        "timestamp": timestamps,
        "open": close - 0.05,
        "high": close + 0.5,
        "low": close - 0.5,
        "close": close,
        "volume": np.full(count, 100.0),
    })


class MarketIntegrationTests(unittest.TestCase):
    def test_market_analysis_connects_regime_signal_backtest_and_report(self):
        candles = sample_candles()
        with patch("data.candle_time.time.time",
                   return_value=(int(candles["timestamp"].iloc[-1]) + 900_000) / 1000):
            result = analyze_market(candles, "15m")

        self.assertEqual(result["backtest_status"], "ok")
        self.assertEqual(len(result["enriched"]), len(result["candles"]))
        self.assertIn("market_signal", result["enriched"])
        self.assertIn(result["enriched"]["market_signal"].iloc[-1],
                      {"BULLISH", "BEARISH", "NEUTRAL", "INSUFFICIENT_DATA"})
        self.assertIn("profit_factor", result["performance"])
        self.assertIsNotNone(result["backtest"])

    @patch("data.run_market.analyze_market")
    @patch("data.run_market.load_candles")
    def test_market_runner_rejects_bad_ohlcv_before_analysis(
        self, mock_load, mock_analyze
    ):
        candles = sample_candles()
        candles.loc[candles.index[-1], "volume"] = -1.0
        mock_load.return_value = candles

        result = _market_result("BTC/USDT", "15m")

        self.assertEqual(result["status"], "invalid_data")
        self.assertEqual(result["data_quality"]["status"], "degraded")
        self.assertEqual(
            result["data_quality"]["quality"]["negative_volume_rows"], 1
        )
        mock_analyze.assert_not_called()
    def test_market_analysis_rejects_empty_closed_candles(self):
        with self.assertRaisesRegex(ValueError, "No closed candles"):
            analyze_market(pd.DataFrame(columns=[
                "timestamp", "open", "high", "low", "close", "volume"
            ]), "15m")

    def test_backtest_can_be_skipped_without_skipping_signal_generation(self):
        candles = sample_candles()
        with patch("data.candle_time.time.time",
                   return_value=(int(candles["timestamp"].iloc[-1]) + 900_000) / 1000):
            result = analyze_market(candles, "15m", include_backtest=False)

        self.assertEqual(result["backtest_status"], "not_requested")
        self.assertIsNone(result["backtest"])
        self.assertIn("market_signal", result["signals"])


if __name__ == "__main__":
    unittest.main()
