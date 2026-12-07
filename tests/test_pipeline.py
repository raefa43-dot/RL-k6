import unittest
from unittest.mock import patch

import pandas as pd

from data.pipeline import update_market_data


def valid_report(rows=3):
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


def candle_frame(timestamps):
    return pd.DataFrame({
        "timestamp": timestamps,
        "open": [100.0] * len(timestamps),
        "high": [102.0] * len(timestamps),
        "low": [98.0] * len(timestamps),
        "close": [101.0] * len(timestamps),
        "volume": [10.0] * len(timestamps),
    })


class PipelineQualityTests(unittest.TestCase):

    @patch("data.pipeline.save_candles")
    @patch("data.pipeline.fetch_candles")
    @patch("data.pipeline.load_candles")
    def test_rejected_data_is_not_saved(
        self, mock_load, mock_fetch, mock_save
    ):
        mock_load.return_value = candle_frame([1000])

        report = valid_report()
        report["missing_intervals"] = 1

        mock_fetch.return_value = (
            candle_frame([1000, 2000, 3000]),
            report,
        )

        results = update_market_data(
            exchange=None,
            symbols=["BTC/USDT"],
            timeframes=["15m"],
        )

        self.assertEqual(results[0]["status"], "FAILED")
        mock_save.assert_not_called()
        self.assertIn("missing_intervals=1", results[0]["error"])

    @patch("data.pipeline.save_candles")
    @patch("data.pipeline.fetch_candles")
    @patch("data.pipeline.load_candles")
    def test_incremental_update_saves_only_new_candles(
        self, mock_load, mock_fetch, mock_save
    ):
        mock_load.return_value = candle_frame([1000])

        mock_fetch.return_value = (
            candle_frame([1000, 2000, 3000]),
            valid_report(3),
        )

        mock_save.return_value = {"rows": 10}

        results = update_market_data(
            exchange=None,
            symbols=["BTC/USDT"],
            timeframes=["15m"],
        )

        self.assertEqual(results[0]["status"], "SUCCESS")
        self.assertEqual(results[0]["downloaded"], 2)
        self.assertEqual(results[0]["stored"], 10)

        mock_fetch.assert_called_once()
        self.assertEqual(
            mock_fetch.call_args.kwargs["since"],
            1000,
        )
        mock_save.assert_called_once()

    @patch("data.pipeline.save_candles")
    @patch("data.pipeline.fetch_candles")
    @patch("data.pipeline.load_candles")
    def test_no_new_candles_does_not_save(
        self, mock_load, mock_fetch, mock_save
    ):
        mock_load.return_value = candle_frame([1000])

        mock_fetch.return_value = (
            candle_frame([1000]),
            valid_report(1),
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
    def test_missing_local_history_starts_full_historical_download(
        self, mock_load, mock_history, mock_save
    ):
        mock_load.side_effect = FileNotFoundError()
        historical_report = valid_report(3000)
        historical_report.update({
            "download_complete": True,
            "batches_used": 3,
        })
        mock_history.return_value = (
            candle_frame(list(range(3000))),
            historical_report,
        )
        mock_save.return_value = {"rows": 3000}

        results = update_market_data(
            exchange=None,
            symbols=["BTC/USDT"],
            timeframes=["15m"],
        )

        self.assertEqual(results[0]["status"], "SUCCESS")
        self.assertEqual(results[0]["downloaded"], 3000)
        self.assertEqual(results[0]["stored"], 3000)
        mock_history.assert_called_once_with(
            None, "BTC/USDT", "15m",
            target=3000, batch_size=1000,
        )
        mock_save.assert_called_once()


    @patch("data.pipeline.save_candles")
    @patch("data.pipeline.fetch_candles")
    @patch("data.pipeline.load_candles")
    def test_changed_overlap_candle_is_rejected(
        self, mock_load, mock_fetch, mock_save
    ):
        mock_load.return_value = candle_frame([1000])

        changed = candle_frame([1000, 2000, 3000])
        changed.loc[0, "close"] = 105.0

        mock_fetch.return_value = (
            changed,
            valid_report(3),
        )

        results = update_market_data(
            exchange=None,
            symbols=["BTC/USDT"],
            timeframes=["15m"],
        )

        self.assertEqual(results[0]["status"], "FAILED")
        self.assertIn(
            "overlap mismatch in close",
            results[0]["error"],
        )
        mock_save.assert_not_called()


    @patch("data.pipeline.save_candles")
    @patch("data.pipeline.fetch_candles")
    @patch("data.pipeline.load_candles")
    def test_incremental_catchup_uses_multiple_batches(
        self, mock_load, mock_fetch, mock_save
    ):
        mock_load.return_value = candle_frame([1000])
        mock_fetch.side_effect = [
            (candle_frame([1000, 2000, 3000]), valid_report(3)),
            (candle_frame([3000, 4000, 5000]), valid_report(3)),
            (candle_frame([5000]), valid_report(1)),
        ]
        mock_save.return_value = {"rows": 5}

        results = update_market_data(
            exchange=None,
            symbols=["BTC/USDT"],
            timeframes=["15m"],
            limit=3,
        )

        self.assertEqual(results[0]["status"], "SUCCESS")
        self.assertEqual(results[0]["downloaded"], 4)
        self.assertTrue(results[0]["catch_up_complete"])
        self.assertEqual(results[0]["batches"], 3)
        self.assertEqual(mock_fetch.call_count, 3)
        self.assertEqual(
            mock_fetch.call_args_list[1].kwargs["since"], 3000
        )
        mock_save.assert_called_once()

    @patch("data.pipeline.save_candles")
    @patch("data.pipeline.fetch_candles")
    @patch("data.pipeline.load_candles")
    def test_incremental_catchup_stops_at_batch_limit(
        self, mock_load, mock_fetch, mock_save
    ):
        mock_load.return_value = candle_frame([1000])

        mock_fetch.side_effect = [
            (candle_frame([start, start + 1000, start + 2000]),
             valid_report(3))
            for start in [1000, 3000, 5000, 7000, 9000]
        ]
        mock_save.return_value = {"rows": 11}

        results = update_market_data(
            exchange=None,
            symbols=["BTC/USDT"],
            timeframes=["15m"],
            limit=3,
        )

        self.assertEqual(results[0]["status"], "PARTIAL")
        self.assertFalse(results[0]["catch_up_complete"])
        self.assertEqual(results[0]["batches"], 5)
        self.assertEqual(mock_fetch.call_count, 5)
        mock_save.assert_called_once()


if __name__ == "__main__":
    unittest.main()
