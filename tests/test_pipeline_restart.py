import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from data.candle_validator import TIMEFRAME_MS
from data.pipeline import update_market_data
from data.storage import load_candles, save_candles


def make_candles(timestamps):
    return pd.DataFrame({
        "timestamp": timestamps,
        "open": [100.0] * len(timestamps),
        "high": [102.0] * len(timestamps),
        "low": [98.0] * len(timestamps),
        "close": [101.0] * len(timestamps),
        "volume": [10.0] * len(timestamps),
    })


def report(rows):
    return {
        "input_rows": rows,
        "valid_rows": rows,
        "invalid_structure_rows": 0,
        "missing_intervals": 0,
        "duplicate_timestamps": 0,
        "invalid_numeric_rows": 0,
        "invalid_timestamp_rows": 0,
        "misaligned_timestamps": 0,
        "invalid_price_rows": 0,
    }


class PipelineRestartTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name)

        self.patcher = patch("data.storage.DATA_DIR", self.data_dir)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.addCleanup(self.temp_dir.cleanup)

        self.interval = TIMEFRAME_MS["15m"]
        self.symbol = "BTC/USDT"
        self.timeframe = "15m"
        self.cursor = self.interval * 100

        save_candles(
            make_candles([self.cursor]),
            self.symbol,
            self.timeframe,
        )

    @patch("data.pipeline.fetch_candles")
    def test_partial_update_resumes_from_saved_history(
        self, mock_fetch
    ):
        mock_fetch.side_effect = [
            (
                make_candles([
                    self.cursor + i * self.interval,
                    self.cursor + (i + 1) * self.interval,
                ]),
                report(2),
            )
            for i in range(5)
        ]

        first_run = update_market_data(
            exchange=None,
            symbols=[self.symbol],
            timeframes=[self.timeframe],
            limit=2,
        )

        self.assertEqual(first_run[0]["status"], "PARTIAL")
        self.assertFalse(first_run[0]["catch_up_complete"])
        self.assertEqual(first_run[0]["batches"], 5)

        saved_after_first_run = load_candles(
            self.symbol, self.timeframe
        )

        self.assertEqual(len(saved_after_first_run), 6)
        self.assertEqual(
            int(saved_after_first_run["timestamp"].iloc[-1]),
            self.cursor + 5 * self.interval,
        )

        mock_fetch.reset_mock()
        mock_fetch.side_effect = [
            (
                make_candles([
                    self.cursor + 5 * self.interval,
                    self.cursor + 6 * self.interval,
                ]),
                report(2),
            ),
            (
                make_candles([
                    self.cursor + 6 * self.interval,
                ]),
                report(1),
            ),
        ]

        second_run = update_market_data(
            exchange=None,
            symbols=[self.symbol],
            timeframes=[self.timeframe],
            limit=2,
        )

        self.assertEqual(second_run[0]["status"], "SUCCESS")
        self.assertTrue(second_run[0]["catch_up_complete"])
        self.assertEqual(second_run[0]["downloaded"], 1)
        self.assertEqual(second_run[0]["batches"], 2)

        self.assertEqual(
            mock_fetch.call_args_list[0].kwargs["since"],
            self.cursor + 5 * self.interval,
        )

        final_data = load_candles(
            self.symbol, self.timeframe
        )

        self.assertEqual(len(final_data), 7)
        self.assertEqual(
            final_data["timestamp"].duplicated().sum(),
            0,
        )
        self.assertEqual(
            int(final_data["timestamp"].iloc[-1]),
            self.cursor + 6 * self.interval,
        )


    @patch("data.pipeline.fetch_candles")
    def test_failed_batch_preserves_saved_history_for_retry(
        self, mock_fetch
    ):
        original = load_candles(self.symbol, self.timeframe)
        original_timestamps = original["timestamp"].tolist()

        mock_fetch.side_effect = [
            (
                make_candles([
                    self.cursor,
                    self.cursor + self.interval,
                ]),
                report(2),
            ),
            (
                make_candles([
                    self.cursor + self.interval,
                    self.cursor + 2 * self.interval,
                ]),
                report(2),
            ),
            ConnectionError("simulated network failure"),
        ]

        failed_run = update_market_data(
            exchange=None,
            symbols=[self.symbol],
            timeframes=[self.timeframe],
            limit=2,
        )

        self.assertEqual(failed_run[0]["status"], "FAILED")
        self.assertIn("simulated network failure", failed_run[0]["error"])

        after_failure = load_candles(self.symbol, self.timeframe)
        self.assertEqual(
            after_failure["timestamp"].tolist(),
            original_timestamps,
        )

        mock_fetch.reset_mock()
        mock_fetch.side_effect = [
            (
                make_candles([
                    self.cursor,
                    self.cursor + self.interval,
                ]),
                report(2),
            ),
            (
                make_candles([
                    self.cursor + self.interval,
                ]),
                report(1),
            ),
        ]

        retry_run = update_market_data(
            exchange=None,
            symbols=[self.symbol],
            timeframes=[self.timeframe],
            limit=2,
        )

        self.assertEqual(retry_run[0]["status"], "SUCCESS")
        self.assertEqual(retry_run[0]["downloaded"], 1)

        final_data = load_candles(self.symbol, self.timeframe)
        self.assertEqual(len(final_data), 2)
        self.assertEqual(
            final_data["timestamp"].duplicated().sum(),
            0,
        )
        self.assertEqual(
            int(final_data["timestamp"].iloc[-1]),
            self.cursor + self.interval,
        )


if __name__ == "__main__":
    unittest.main()
