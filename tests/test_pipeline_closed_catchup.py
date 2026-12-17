import unittest
from unittest.mock import patch
import pandas as pd
from data.candle_validator import TIMEFRAME_MS
from data.pipeline import update_market_data

class FakeExchange:
    def __init__(self, now_ms):
        self.now_ms = now_ms
    def milliseconds(self):
        return self.now_ms

def candles(timestamps):
    return pd.DataFrame({
        "timestamp": timestamps, "open": [100.0] * len(timestamps),
        "high": [102.0] * len(timestamps), "low": [98.0] * len(timestamps),
        "close": [101.0] * len(timestamps), "volume": [10.0] * len(timestamps),
    })

def valid_report(rows):
    return {
        "input_rows": rows, "valid_rows": rows, "invalid_structure_rows": 0,
        "missing_intervals": 0, "duplicate_timestamps": 0,
        "invalid_numeric_rows": 0, "invalid_timestamp_rows": 0,
        "misaligned_timestamps": 0, "invalid_price_rows": 0,
    }

class ClosedCandleCatchupTests(unittest.TestCase):
    def setUp(self):
        self.interval = TIMEFRAME_MS["15m"]
        self.expected = 9 * self.interval
        self.exchange = FakeExchange(10 * self.interval + 1234)
    @patch("data.pipeline.save_candles")
    @patch("data.pipeline.fetch_candles")
    @patch("data.pipeline.load_candles")
    def test_empty_response_does_not_claim_catchup_when_behind(self, mock_load, mock_fetch, mock_save):
        mock_load.return_value = candles([7 * self.interval])
        mock_fetch.return_value = (pd.DataFrame(), {"valid_rows": 0})
        result = update_market_data(self.exchange, symbols=["BTC/USDT"], timeframes=["15m"])[0]
        self.assertEqual(result["status"], "PARTIAL")
        self.assertFalse(result["catch_up_complete"])
        self.assertEqual(result["downloaded"], 0)
        mock_save.assert_not_called()
    @patch("data.pipeline.save_candles")
    @patch("data.pipeline.fetch_candles")
    @patch("data.pipeline.load_candles")
    def test_empty_response_is_complete_when_local_data_is_current(self, mock_load, mock_fetch, mock_save):
        mock_load.return_value = candles([self.expected])
        mock_fetch.return_value = (pd.DataFrame(), {"valid_rows": 0})
        result = update_market_data(self.exchange, symbols=["BTC/USDT"], timeframes=["15m"])[0]
        self.assertEqual(result["status"], "NO_NEW_DATA")
        self.assertTrue(result["catch_up_complete"])
        mock_save.assert_not_called()
    @patch("data.pipeline.save_candles")
    @patch("data.pipeline.fetch_candles")
    @patch("data.pipeline.load_candles")
    def test_reaching_latest_closed_candle_marks_update_complete(self, mock_load, mock_fetch, mock_save):
        mock_load.return_value = candles([7 * self.interval])
        mock_fetch.return_value = (candles([7 * self.interval, self.expected]), valid_report(2))
        mock_save.return_value = {"rows": 2}
        result = update_market_data(self.exchange, symbols=["BTC/USDT"], timeframes=["15m"])[0]
        self.assertEqual(result["status"], "SUCCESS")
        self.assertTrue(result["catch_up_complete"])
        self.assertEqual(result["downloaded"], 1)
        mock_save.assert_called_once()

if __name__ == "__main__":
    unittest.main()
