import unittest

from data.downloader import fetch_candles
from data.history_downloader import fetch_historical_candles
from data.candle_validator import TIMEFRAME_MS


class FakeExchange:

    def __init__(self, rows, now_ms):
        self.rows = rows
        self.now_ms = now_ms
        self.calls = []

    def milliseconds(self):
        return self.now_ms

    def fetch_ohlcv(
        self,
        symbol,
        timeframe,
        since=None,
        limit=None,
    ):
        self.calls.append({
            "symbol": symbol,
            "timeframe": timeframe,
            "since": since,
            "limit": limit,
        })

        rows = self.rows

        if since is not None:
            rows = [
                row for row in rows
                if row[0] >= since
            ]

        if limit is not None:
            rows = rows[:limit]

        return rows


def make_candle(timestamp, close=100):
    return [
        timestamp,
        close,
        close + 2,
        close - 2,
        close + 1,
        10,
    ]


class DownloaderTests(unittest.TestCase):

    def test_fetch_isolates_malformed_row_structures(self):
        interval = TIMEFRAME_MS["15m"]
        now = interval * 10 + 1

        rows = [
            make_candle(interval * 8),
            None,
            [interval * 9, 100, 102, 98, 101],
        ]

        exchange = FakeExchange(rows, now)
        df, report = fetch_candles(
            exchange, "BTC/USDT", "15m", limit=10,
        )

        self.assertEqual(len(df), 1)
        self.assertEqual(report["input_rows"], 3)
        self.assertEqual(report["invalid_structure_rows"], 2)

    def test_fetch_excludes_open_candle(self):
        interval = TIMEFRAME_MS["15m"]
        now = interval * 4

        rows = [
            make_candle(interval),
            make_candle(interval * 2),
            make_candle(interval * 3),
            make_candle(interval * 4),
        ]

        exchange = FakeExchange(rows, now)

        df, report = fetch_candles(
            exchange,
            "BTC/USDT",
            "15m",
            limit=4,
        )

        self.assertEqual(len(df), 3)
        self.assertEqual(report["input_rows"], 3)
        self.assertEqual(
            int(df["timestamp"].iloc[-1]),
            interval * 3,
        )

    def test_fetch_returns_empty_result_for_empty_response(self):
        exchange = FakeExchange(
            [],
            TIMEFRAME_MS["15m"] * 10,
        )

        df, report = fetch_candles(
            exchange,
            "BTC/USDT",
            "15m",
            limit=10,
        )

        self.assertTrue(df.empty)
        self.assertEqual(report["valid_rows"], 0)
        self.assertEqual(report["timeframe"], "15m")

    def test_fetch_returns_empty_result_when_only_open_candle_exists(self):
        interval = TIMEFRAME_MS["15m"]
        now = interval * 4

        exchange = FakeExchange(
            [make_candle(interval * 4)],
            now,
        )

        df, report = fetch_candles(
            exchange,
            "BTC/USDT",
            "15m",
            limit=10,
        )

        self.assertTrue(df.empty)
        self.assertEqual(report["valid_rows"], 0)

    def test_historical_download_uses_multiple_batches(self):
        interval = TIMEFRAME_MS["15m"]
        now = interval * 10 + 1

        rows = [
            make_candle(interval * 7),
            make_candle(interval * 8),
            make_candle(interval * 9),
        ]

        exchange = FakeExchange(rows, now)

        df, report = fetch_historical_candles(
            exchange,
            "BTC/USDT",
            "15m",
            target=3,
            batch_size=2,
        )

        self.assertEqual(len(df), 3)
        self.assertTrue(report["download_complete"])
        self.assertEqual(report["target_candles"], 3)
        self.assertEqual(len(exchange.calls), 2)

    def test_historical_incomplete_download_is_reported(self):
        interval = TIMEFRAME_MS["15m"]
        now = interval * 10 + 1

        rows = [
            make_candle(interval * 7),
            make_candle(interval * 8),
        ]

        exchange = FakeExchange(rows, now)

        df, report = fetch_historical_candles(
            exchange,
            "BTC/USDT",
            "15m",
            target=3,
            batch_size=2,
        )

        self.assertEqual(len(df), 2)
        self.assertFalse(report["download_complete"])
        self.assertEqual(report["target_candles"], 3)

    def test_historical_rejects_invalid_target(self):
        exchange = FakeExchange([], 10**15)

        with self.assertRaises(ValueError):
            fetch_historical_candles(
                exchange,
                "BTC/USDT",
                "15m",
                target=1,
            )

    def test_historical_rejects_unsupported_timeframe(self):
        exchange = FakeExchange([], 10**15)

        with self.assertRaises(ValueError):
            fetch_historical_candles(
                exchange,
                "BTC/USDT",
                "2h",
                target=10,
            )


    def test_fetch_reports_missing_candle_gap(self):
        interval = TIMEFRAME_MS["15m"]
        now = interval * 5 + 1

        rows = [
            make_candle(interval),
            make_candle(interval * 3),
        ]

        exchange = FakeExchange(rows, now)

        df, report = fetch_candles(
            exchange, "BTC/USDT", "15m", limit=10
        )

        self.assertEqual(len(df), 2)
        self.assertEqual(report["missing_intervals"], 1)

    def test_fetch_reports_duplicate_timestamps(self):
        interval = TIMEFRAME_MS["15m"]
        now = interval * 5 + 1

        rows = [
            make_candle(interval),
            make_candle(interval),
            make_candle(interval * 2),
        ]

        exchange = FakeExchange(rows, now)

        df, report = fetch_candles(
            exchange, "BTC/USDT", "15m", limit=10
        )

        self.assertEqual(len(df), 2)
        self.assertEqual(report["duplicate_timestamps"], 1)

    def test_fetch_excludes_misaligned_timestamp(self):
        interval = TIMEFRAME_MS["15m"]
        now = interval * 5 + 1

        rows = [
            make_candle(interval),
            make_candle(interval * 2 + 1),
            make_candle(interval * 3),
        ]

        exchange = FakeExchange(rows, now)

        df, report = fetch_candles(
            exchange, "BTC/USDT", "15m", limit=10
        )

        self.assertEqual(len(df), 2)
        self.assertEqual(report["misaligned_timestamps"], 1)

    def test_fetch_excludes_invalid_ohlcv_candle(self):
        interval = TIMEFRAME_MS["15m"]
        now = interval * 5 + 1

        invalid = make_candle(interval * 2)
        invalid[2] = invalid[1] - 1

        rows = [
            make_candle(interval),
            invalid,
            make_candle(interval * 3),
        ]

        exchange = FakeExchange(rows, now)

        df, report = fetch_candles(
            exchange, "BTC/USDT", "15m", limit=10
        )

        self.assertEqual(len(df), 2)
        self.assertEqual(report["invalid_price_rows"], 1)


    def test_historical_rejects_non_integer_target(self):
        for target in (True, 2.5, 2.0, "10"):
            with self.subTest(target=target):
                exchange = FakeExchange([], 10**15)
                with self.assertRaises((TypeError, ValueError)):
                    fetch_historical_candles(
                        exchange, "BTC/USDT", "15m",
                        target=target,
                    )
                self.assertEqual(exchange.calls, [])

    def test_historical_rejects_invalid_batch_size(self):
        for batch_size in (0, -1, 1.5, True):
            with self.subTest(batch_size=batch_size):
                exchange = FakeExchange([], 10**15)
                with self.assertRaises((TypeError, ValueError)):
                    fetch_historical_candles(
                        exchange, "BTC/USDT", "15m",
                        target=10,
                        batch_size=batch_size,
                    )
                self.assertEqual(exchange.calls, [])


    def test_historical_reports_duplicate_timestamps(self):
        interval = TIMEFRAME_MS["15m"]
        now = interval * 10 + 1

        rows = [
            make_candle(interval * 8, close=100),
            make_candle(interval * 8, close=110),
            make_candle(interval * 9, close=120),
        ]

        exchange = FakeExchange(rows, now)
        df, report = fetch_historical_candles(
            exchange, "BTC/USDT", "15m",
            target=2,
            batch_size=10,
        )

        self.assertEqual(len(df), 2)
        self.assertEqual(report["duplicate_timestamps"], 1)
        self.assertEqual(float(df["close"].iloc[0]), 111)

    def test_historical_isolates_malformed_row_structures(self):
        interval = TIMEFRAME_MS["15m"]
        now = interval * 10 + 1

        rows = [
            make_candle(interval * 8),
            None,
            [interval * 9, 100, 102, 98, 101],
            {"timestamp": interval * 10},
        ]

        class MalformedStructureExchange(FakeExchange):
            def fetch_ohlcv(self, symbol, timeframe, since=None, limit=None):
                self.calls.append({
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "since": since,
                    "limit": limit,
                })
                return self.rows

        exchange = MalformedStructureExchange(rows, now)
        df, report = fetch_historical_candles(
            exchange, "BTC/USDT", "15m",
            target=2,
            batch_size=10,
        )

        self.assertEqual(len(df), 1)
        self.assertEqual(report["invalid_structure_rows"], 3)
        self.assertFalse(report["download_complete"])

    def test_historical_skips_malformed_timestamp_without_crashing(self):
        interval = TIMEFRAME_MS["15m"]
        now = interval * 10 + 1

        rows = [
            make_candle(interval * 8),
            [None, 100, 102, 98, 101, 10],
            make_candle(interval * 9),
        ]

        class MalformedTimestampExchange(FakeExchange):
            def fetch_ohlcv(self, symbol, timeframe, since=None, limit=None):
                self.calls.append({
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "since": since,
                    "limit": limit,
                })
                return self.rows

        exchange = MalformedTimestampExchange(rows, now)
        df, report = fetch_historical_candles(
            exchange, "BTC/USDT", "15m",
            target=2,
            batch_size=10,
        )

        self.assertEqual(len(df), 2)
        self.assertEqual(report["invalid_timestamp_rows"], 1)

if __name__ == "__main__":
    unittest.main()
