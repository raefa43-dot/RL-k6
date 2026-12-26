import unittest
from unittest.mock import patch

import pandas as pd

from data.candle_validator import TIMEFRAME_MS
from data.pipeline import _data_freshness, update_market_data


class FakeExchange:
    def __init__(self, now_ms):
        self.now_ms = now_ms

    def milliseconds(self):
        return self.now_ms


class PipelineFreshnessTests(unittest.TestCase):
    def setUp(self):
        self.interval = TIMEFRAME_MS["15m"]

    def test_current_latest_closed_candle_is_fresh(self):
        exchange = FakeExchange(10 * self.interval + 123)
        result = _data_freshness(exchange, "15m", 9 * self.interval)
        self.assertEqual(result["status"], "fresh")
        self.assertEqual(result["age_intervals"], 0)

    def test_older_candles_report_exact_age_in_intervals(self):
        exchange = FakeExchange(10 * self.interval + 123)
        result = _data_freshness(exchange, "15m", 6 * self.interval)
        self.assertEqual(result["status"], "stale")
        self.assertEqual(result["age_intervals"], 3)

    def test_future_candle_is_not_reported_as_fresh(self):
        exchange = FakeExchange(10 * self.interval + 123)
        result = _data_freshness(exchange, "15m", 10 * self.interval)
        self.assertEqual(result["status"], "future")
        self.assertEqual(result["age_intervals"], -1)

    @patch("data.pipeline.fetch_candles")
    @patch("data.pipeline.load_candles")
    def test_future_stored_candle_is_rejected_before_incremental_fetch(
        self, mock_load, mock_fetch
    ):
        mock_load.return_value = pd.DataFrame({
            "timestamp": [10 * self.interval],
            "open": [100.0], "high": [102.0], "low": [98.0],
            "close": [101.0], "volume": [10.0],
        })
        result = update_market_data(
            FakeExchange(10 * self.interval + 123),
            symbols=["BTC/USDT"], timeframes=["15m"],
        )[0]
        self.assertEqual(result["status"], "FAILED")
        self.assertIn("ahead of the latest closed", result["error"])
        mock_fetch.assert_not_called()

    def test_freshness_is_unknown_without_exchange_clock(self):
        result = _data_freshness(object(), "15m", 9 * self.interval)
        self.assertEqual(result["status"], "unknown")
        self.assertIsNone(result["age_intervals"])

    @patch("data.pipeline.save_candles")
    @patch("data.pipeline.fetch_candles")
    @patch("data.pipeline.load_candles")
    def test_update_result_exposes_stale_age_and_quality_summary(
        self, mock_load, mock_fetch, mock_save
    ):
        mock_load.return_value = pd.DataFrame({
            "timestamp": [6 * self.interval],
            "open": [100.0], "high": [102.0], "low": [98.0],
            "close": [101.0], "volume": [10.0],
        })
        mock_fetch.return_value = (pd.DataFrame(), {"valid_rows": 0})
        result = update_market_data(
            FakeExchange(10 * self.interval + 123),
            symbols=["BTC/USDT"], timeframes=["15m"],
        )[0]
        self.assertEqual(result["status"], "PARTIAL")
        self.assertEqual(result["freshness"]["status"], "stale")
        self.assertEqual(result["freshness"]["age_intervals"], 3)
        self.assertIn("quality", result)
        self.assertEqual(result["gaps"], 0)
        self.assertEqual(result["duplicates"], 0)
        mock_save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
