import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from data.storage import load_candles, save_candles
from data.candle_validator import TIMEFRAME_MS


class StorageQualityTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name)
        self.patcher = patch("data.storage.DATA_DIR", self.data_dir)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.addCleanup(self.temp_dir.cleanup)

        self.interval = TIMEFRAME_MS["15m"]

    def make_df(self, timestamps, close_values=None):
        if close_values is None:
            close_values = [100] * len(timestamps)

        rows = []
        for timestamp, close in zip(timestamps, close_values):
            rows.append({
                "timestamp": timestamp,
                "open": close,
                "high": close + 2,
                "low": close - 2,
                "close": close + 1,
                "volume": 10,
            })

        return pd.DataFrame(rows)

    def test_saves_valid_candles(self):
        df = self.make_df([
            self.interval * 10,
            self.interval * 11,
        ])

        result = save_candles(df, "BTC/USDT", "15m")

        self.assertEqual(result["rows"], 2)
        self.assertTrue(Path(result["path"]).exists())

    def test_rejects_gap_without_creating_file(self):
        df = self.make_df([
            self.interval * 10,
            self.interval * 12,
        ])

        with self.assertRaisesRegex(ValueError, "missing_intervals"):
            save_candles(df, "BTC/USDT", "15m")

        folder = self.data_dir / "candles"
        self.assertFalse(
            (folder / "BTC_USDT_15m.csv").exists()
        )

    def test_rejects_duplicate_timestamps(self):
        timestamp = self.interval * 10
        df = self.make_df([timestamp, timestamp])

        with self.assertRaisesRegex(ValueError, "duplicate_timestamps"):
            save_candles(df, "BTC/USDT", "15m")

    def test_rejects_invalid_ohlcv(self):
        df = self.make_df([self.interval * 10])
        df.loc[0, "high"] = 1

        with self.assertRaisesRegex(ValueError, "invalid_price_rows"):
            save_candles(df, "BTC/USDT", "15m")

    def test_rejected_update_preserves_existing_file(self):
        original = self.make_df([
            self.interval * 10,
            self.interval * 11,
        ])

        result = save_candles(original, "BTC/USDT", "15m")
        path = Path(result["path"])
        original_bytes = path.read_bytes()

        bad_update = self.make_df([
            self.interval * 12,
            self.interval * 14,
        ])

        with self.assertRaises(ValueError):
            save_candles(bad_update, "BTC/USDT", "15m")

        self.assertEqual(path.read_bytes(), original_bytes)

    def test_overlapping_update_merges_without_duplicate_rows(self):
        original = self.make_df([
            self.interval * 10,
            self.interval * 11,
        ])

        save_candles(original, "BTC/USDT", "15m")

        update = self.make_df(
            [
                self.interval * 11,
                self.interval * 12,
            ],
            close_values=[200, 300],
        )

        result = save_candles(update, "BTC/USDT", "15m")

        stored = pd.read_csv(result["path"])

        self.assertEqual(len(stored), 3)
        self.assertEqual(
            stored["timestamp"].duplicated().sum(),
            0,
        )
        self.assertEqual(stored.iloc[1]["open"], 200)


    def test_corrupted_old_history_is_rejected(self):
        original = self.make_df([
            self.interval * 10,
            self.interval * 11,
        ])
        result = save_candles(original, "BTC/USDT", "15m")
        path = Path(result["path"])

        stored = pd.read_csv(path)
        stored.loc[0, "low"] = stored.loc[0, "high"] + 10
        stored.to_csv(path, index=False)
        original_bytes = path.read_bytes()

        update = self.make_df([self.interval * 12])

        with self.assertRaises(ValueError):
            save_candles(update, "BTC/USDT", "15m")

        self.assertEqual(path.read_bytes(), original_bytes)

    def test_failed_csv_write_preserves_existing_file(self):
        original = self.make_df([
            self.interval * 10,
            self.interval * 11,
        ])
        result = save_candles(original, "BTC/USDT", "15m")
        path = Path(result["path"])
        original_bytes = path.read_bytes()

        update = self.make_df([self.interval * 12])

        with patch(
            "pandas.DataFrame.to_csv",
            side_effect=OSError("simulated write failure"),
        ):
            with self.assertRaisesRegex(OSError, "simulated write failure"):
                save_candles(update, "BTC/USDT", "15m")

        self.assertEqual(path.read_bytes(), original_bytes)

    def test_load_rejects_corrupted_stored_candles(self):
        original = self.make_df([
            self.interval * 10,
            self.interval * 11,
        ])
        result = save_candles(original, "BTC/USDT", "15m")
        path = Path(result["path"])

        stored = pd.read_csv(path)
        stored.loc[0, "low"] = stored.loc[0, "high"] + 10
        stored.to_csv(path, index=False)

        with self.assertRaises(ValueError):
            load_candles("BTC/USDT", "15m")


    def test_rejects_unsupported_timeframe_before_creating_folder(self):
        df = self.make_df([self.interval * 10])

        with self.assertRaises(ValueError):
            save_candles(df, "BTC/USDT", "../../outside")

        self.assertFalse((self.data_dir / "candles").exists())

    def test_rejects_path_traversal_symbol_before_creating_folder(self):
        df = self.make_df([self.interval * 10])

        with self.assertRaises(ValueError):
            save_candles(df, "../../outside", "15m")

        self.assertFalse((self.data_dir / "candles").exists())

    def test_rejects_empty_or_non_string_symbol(self):
        df = self.make_df([self.interval * 10])

        for symbol in ("", "   ", None, 123):
            with self.subTest(symbol=symbol):
                with self.assertRaises(ValueError):
                    save_candles(df, symbol, "15m")

        self.assertFalse((self.data_dir / "candles").exists())

    def test_rejects_non_string_timeframe(self):
        df = self.make_df([self.interval * 10])

        for timeframe in (None, 15, ""):
            with self.subTest(timeframe=timeframe):
                with self.assertRaises(ValueError):
                    save_candles(df, "BTC/USDT", timeframe)

        self.assertFalse((self.data_dir / "candles").exists())


if __name__ == "__main__":
    unittest.main()
