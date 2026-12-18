import unittest

from data.candle_validator import validate_ohlcv, TIMEFRAME_MS


class CandleValidatorTests(unittest.TestCase):

    def candle(self, timestamp, close=100):
        return [
            timestamp,
            close,
            close + 2,
            close - 2,
            close + 1,
            10,
        ]

    def test_valid_aligned_candles(self):
        interval = TIMEFRAME_MS["15m"]
        rows = [
            self.candle(interval),
            self.candle(interval * 2),
            self.candle(interval * 3),
        ]

        df, report = validate_ohlcv(rows, "15m")

        self.assertEqual(len(df), 3)
        self.assertEqual(report["input_rows"], 3)

    def test_duplicate_is_reported(self):
        interval = TIMEFRAME_MS["15m"]
        rows = [
            self.candle(interval),
            self.candle(interval),
            self.candle(interval * 2),
        ]

        df, report = validate_ohlcv(rows, "15m")

        self.assertEqual(report["duplicate_timestamps"], 1)
        self.assertEqual(len(df), 2)

    def test_gap_is_reported(self):
        interval = TIMEFRAME_MS["15m"]
        rows = [
            self.candle(interval),
            self.candle(interval * 3),
        ]

        df, report = validate_ohlcv(rows, "15m")

        self.assertEqual(report["missing_intervals"], 1)

    def test_misaligned_timestamp_is_reported(self):
        interval = TIMEFRAME_MS["15m"]
        rows = [
            self.candle(interval + 1),
            self.candle(interval * 2),
        ]

        df, report = validate_ohlcv(rows, "15m")

        self.assertEqual(report["misaligned_timestamps"], 1)

    def test_negative_timestamp_is_reported(self):
        interval = TIMEFRAME_MS["15m"]
        rows = [
            self.candle(-interval),
            self.candle(interval * 2),
        ]

        df, report = validate_ohlcv(rows, "15m")

        self.assertEqual(report["invalid_timestamp_rows"], 1)
        self.assertEqual(len(df), 1)

    def test_invalid_numeric_row_is_reported(self):
        interval = TIMEFRAME_MS["15m"]
        rows = [
            self.candle(interval),
            [interval * 2, 100, 102, 98, "bad", 10],
        ]

        df, report = validate_ohlcv(rows, "15m")

        self.assertEqual(report["invalid_numeric_rows"], 1)
        self.assertEqual(report["input_rows"], 2)
        self.assertEqual(len(df), 1)


    def test_boolean_ohlcv_values_are_counted_as_invalid_numeric_rows(self):
        interval = TIMEFRAME_MS["15m"]
        rows = [
            self.candle(interval),
            [interval * 2, True, 102, 98, 101, 10],
            [interval * 3, True, 102, 98, 101, 10],
            [interval * 4, 100, 102, 98, 101, False],
        ]

        df, report = validate_ohlcv(rows, "15m")

        self.assertEqual(len(df), 1)
        self.assertEqual(report["invalid_numeric_rows"], 3)
        self.assertEqual(report["valid_rows"], 1)


    def test_timestamp_above_int64_range_is_rejected(self):
        interval = TIMEFRAME_MS["15m"]
        rows = [self.candle(interval), self.candle(2**63)]

        df, report = validate_ohlcv(rows, "15m")

        self.assertEqual(len(df), 1)
        self.assertEqual(report["invalid_timestamp_rows"], 1)


    def test_malformed_row_structures_are_reported_and_isolated(self):
        interval = TIMEFRAME_MS["15m"]

        valid = [interval, 100, 102, 98, 101, 10]
        short = [interval * 2, 100, 102, 98, 101]
        long = [interval * 3, 100, 102, 98, 101, 10, 999]

        rows = [valid, short, long, None]

        df, report = validate_ohlcv(rows, "15m")

        self.assertEqual(len(df), 1)
        self.assertEqual(report["input_rows"], 4)
        self.assertEqual(report["valid_rows"], 1)
        self.assertEqual(report["invalid_structure_rows"], 3)
        self.assertEqual(int(df["timestamp"].iloc[0]), interval)


if __name__ == "__main__":
    unittest.main()
