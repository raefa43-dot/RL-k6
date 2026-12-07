import unittest
from unittest.mock import patch

import pandas as pd

from data.downloader import fetch_candles
from data.pipeline import update_market_data


class EmptyExchange:
    def fetch_ohlcv(self, symbol, **kwargs):
        return []


class BrokenExchange:
    def fetch_ohlcv(self, symbol, **kwargs):
        raise ConnectionError("simulated network failure")


def local_frame():
    return pd.DataFrame({
        "timestamp": [900000],
        "open": [100.0],
        "high": [102.0],
        "low": [98.0],
        "close": [101.0],
        "volume": [10.0],
    })


class EmptyResponseTests(unittest.TestCase):

    def test_empty_successful_response_returns_empty_frame(self):
        df, report = fetch_candles(
            EmptyExchange(), "BTC/USDT", "15m"
        )
        self.assertTrue(df.empty)
        self.assertEqual(report["valid_rows"], 0)

    def test_connection_error_is_not_hidden(self):
        with self.assertRaises(ConnectionError):
            fetch_candles(
                BrokenExchange(), "BTC/USDT", "15m"
            )

    @patch("data.pipeline.save_candles")
    @patch("data.pipeline.fetch_candles")
    @patch("data.pipeline.load_candles")
    def test_empty_response_with_local_history_is_no_new_data(
        self, mock_load, mock_fetch, mock_save
    ):
        mock_load.return_value = local_frame()
        mock_fetch.return_value = (
            pd.DataFrame(),
            {"valid_rows": 0},
        )

        results = update_market_data(
            exchange=None,
            symbols=["BTC/USDT"],
            timeframes=["15m"],
        )

        self.assertEqual(results[0]["status"], "NO_NEW_DATA")
        self.assertEqual(results[0]["downloaded"], 0)
        mock_save.assert_not_called()

    @patch("data.pipeline.save_candles")
    @patch("data.pipeline.fetch_historical_candles")
    @patch("data.pipeline.load_candles")
    def test_empty_historical_response_without_local_history_fails(
        self, mock_load, mock_historical, mock_save
    ):
        mock_load.side_effect = FileNotFoundError()
        mock_historical.return_value = (
            pd.DataFrame(),
            {"valid_rows": 0},
        )

        results = update_market_data(
            exchange=None,
            symbols=["BTC/USDT"],
            timeframes=["15m"],
        )

        self.assertEqual(results[0]["status"], "FAILED")
        self.assertIn("no closed candle history", results[0]["error"])
        mock_save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
