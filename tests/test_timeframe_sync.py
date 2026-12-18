import unittest
import pandas as pd

from engines.timeframe_sync import aggregate_asof


class TimeframeSyncTests(unittest.TestCase):

    def setUp(self):
        rows = []

        # 16 شمعة ربع ساعة: من 08:00 إلى 12:00
        for i in range(16):
            rows.append({
                "timestamp": 1764576000000 + i * 900000,
                "open": 100 + i,
                "high": 102 + i,
                "low": 99 + i,
                "close": 101 + i,
                "volume": 10 + i,
            })

        self.df = pd.DataFrame(rows)
        self.start = 1764576000000

    def test_partial_four_hour_candle(self):
        # الساعة 10:15: تسع شموع ربع ساعة أغلقت
        result = aggregate_asof(
            self.df,
            source_timeframe="15m",
            target_timeframe="4h",
            as_of_ms=self.start + 9 * 900000,
        )

        self.assertEqual(result["timestamp"], self.start)
        self.assertEqual(result["open"], 100)
        self.assertEqual(result["high"], 110)
        self.assertEqual(result["low"], 99)
        self.assertEqual(result["close"], 109)
        self.assertEqual(result["volume"], 126)
        self.assertFalse(result["is_complete"])

    def test_future_candles_are_excluded(self):
        # لا يجوز استخدام أي شمعة لم تكن مغلقة عند 10:15
        result = aggregate_asof(
            self.df,
            source_timeframe="15m",
            target_timeframe="4h",
            as_of_ms=self.start + 9 * 900000,
        )

        self.assertEqual(result["high"], 110)
        self.assertEqual(result["close"], 109)
        self.assertEqual(result["volume"], 126)

    def test_four_hour_candle_is_complete_at_boundary(self):
        # الساعة 12:00: اكتملت شموع الأربع ساعات
        result = aggregate_asof(
            self.df,
            source_timeframe="15m",
            target_timeframe="4h",
            as_of_ms=self.start + 16 * 900000,
        )

        self.assertEqual(result["timestamp"], self.start)
        self.assertEqual(result["open"], 100)
        self.assertEqual(result["high"], 117)
        self.assertEqual(result["low"], 99)
        self.assertEqual(result["close"], 116)
        self.assertEqual(result["volume"], 280)
        self.assertTrue(result["is_complete"])


    def test_one_millisecond_after_four_hour_close(self):
        # بعد إغلاق الأربع ساعات بمللي ثانية واحدة،
        # لم تغلق بعد أي شمعة 15 دقيقة من الفترة الجديدة.
        result = aggregate_asof(
            self.df,
            source_timeframe="15m",
            target_timeframe="4h",
            as_of_ms=self.start + 16 * 900000 + 1,
        )

        self.assertEqual(result["timestamp"], self.start)
        self.assertEqual(result["open"], 100)
        self.assertEqual(result["high"], 117)
        self.assertEqual(result["low"], 99)
        self.assertEqual(result["close"], 116)
        self.assertEqual(result["volume"], 280)
        self.assertTrue(result["is_complete"])

    def test_missing_source_candle_is_rejected(self):
        # حذف شمعة 15 دقيقة من منتصف الفترة.
        incomplete = self.df.drop(index=4).reset_index(drop=True)

        with self.assertRaisesRegex(ValueError, "Incomplete source coverage"):
            aggregate_asof(
                incomplete,
                source_timeframe="15m",
                target_timeframe="4h",
                as_of_ms=self.start + 9 * 900000,
            )


    def test_all_supported_timeframe_pairs(self):
        from data.candle_validator import TIMEFRAME_MS

        pairs = [
            ("15m", "30m"),
            ("15m", "1h"),
            ("15m", "4h"),
            ("30m", "1h"),
            ("30m", "4h"),
            ("1h", "4h"),
        ]

        for source_tf, target_tf in pairs:
            with self.subTest(source=source_tf, target=target_tf):
                source_ms = TIMEFRAME_MS[source_tf]
                target_ms = TIMEFRAME_MS[target_tf]
                count = target_ms // source_ms

                rows = []
                for i in range(count):
                    rows.append({
                        "timestamp": i * source_ms,
                        "open": 100 + i,
                        "high": 102 + i,
                        "low": 99 + i,
                        "close": 101 + i,
                        "volume": 10 + i,
                    })

                result = aggregate_asof(
                    pd.DataFrame(rows),
                    source_timeframe=source_tf,
                    target_timeframe=target_tf,
                    as_of_ms=target_ms,
                )

                self.assertEqual(result["timestamp"], 0)
                self.assertEqual(result["source_candles"], count)
                self.assertEqual(result["open"], 100)
                self.assertEqual(result["high"], 101 + count)
                self.assertEqual(result["low"], 99)
                self.assertEqual(result["close"], 100 + count)
                self.assertEqual(
                    result["volume"],
                    sum(10 + i for i in range(count)),
                )
                self.assertTrue(result["is_complete"])


    def test_negative_volume_is_rejected(self):
        invalid = self.df.copy()
        invalid.loc[3, "volume"] = -1

        with self.assertRaises(ValueError):
            aggregate_asof(
                invalid, "15m", "4h",
                self.start + 9 * 900000,
            )

    def test_invalid_high_is_rejected(self):
        invalid = self.df.copy()
        invalid.loc[3, "high"] = 98

        with self.assertRaises(ValueError):
            aggregate_asof(
                invalid, "15m", "4h",
                self.start + 9 * 900000,
            )

    def test_invalid_low_is_rejected(self):
        invalid = self.df.copy()
        invalid.loc[3, "low"] = 106

        with self.assertRaises(ValueError):
            aggregate_asof(
                invalid, "15m", "4h",
                self.start + 9 * 900000,
            )

    def test_infinite_values_are_rejected(self):
        invalid = self.df.copy()
        invalid["close"] = invalid["close"].astype(float)
        invalid.loc[3, "close"] = float("inf")

        with self.assertRaises(ValueError):
            aggregate_asof(
                invalid, "15m", "4h",
                self.start + 9 * 900000,
            )

    def test_duplicate_timestamps_are_rejected(self):
        invalid = pd.concat(
            [self.df, self.df.iloc[[3]]],
            ignore_index=True,
        )

        with self.assertRaisesRegex(ValueError, "Duplicate"):
            aggregate_asof(
                invalid, "15m", "4h",
                self.start + 9 * 900000,
            )

    def test_shuffled_source_rows_are_handled(self):
        shuffled = self.df.sample(
            frac=1, random_state=42
        ).reset_index(drop=True)

        result = aggregate_asof(
            shuffled, "15m", "4h",
            self.start + 9 * 900000,
        )

        self.assertEqual(result["open"], 100)
        self.assertEqual(result["high"], 110)
        self.assertEqual(result["low"], 99)
        self.assertEqual(result["close"], 109)
        self.assertEqual(result["volume"], 126)

    def test_missing_first_source_candle_is_rejected(self):
        incomplete = self.df.drop(index=0).reset_index(drop=True)

        with self.assertRaisesRegex(ValueError, "Incomplete source coverage"):
            aggregate_asof(
                incomplete, "15m", "4h",
                self.start + 9 * 900000,
            )

    def test_missing_last_expected_source_candle_is_rejected(self):
        incomplete = self.df.drop(index=8).reset_index(drop=True)

        with self.assertRaises(ValueError):
            aggregate_asof(
                incomplete, "15m", "4h",
                self.start + 9 * 900000,
            )


    def test_accepts_numpy_integer_decision_time(self):
        result = aggregate_asof(
            self.df,
            source_timeframe="15m",
            target_timeframe="4h",
            as_of_ms=__import__("numpy").int64(self.start + 9 * 900000),
        )
        self.assertEqual(result["close"], 109)

    def test_boolean_source_values_are_rejected(self):
        for column in ("timestamp", "open", "high", "low", "close", "volume"):
            with self.subTest(column=column):
                invalid = self.df.copy()
                invalid[column] = invalid[column].astype(object)
                invalid.loc[3, column] = True
                with self.assertRaisesRegex(ValueError, "Boolean values"):
                    aggregate_asof(
                        invalid, "15m", "4h",
                        self.start + 9 * 900000,
                    )

    def test_invalid_future_ohlcv_is_ignored_until_candle_closes(self):
        future = self.df.copy()
        future["open"] = future["open"].astype(object)
        future.loc[10, "open"] = True

        result = aggregate_asof(
            future, "15m", "4h",
            self.start + 9 * 900000,
        )

        self.assertEqual(result["close"], 109)
        self.assertEqual(result["source_candles"], 9)

    def test_invalid_older_ohlcv_outside_target_period_is_ignored(self):
        older = pd.DataFrame([{
            "timestamp": self.start - 900000,
            "open": 100,
            "high": 102,
            "low": 99,
            "close": True,
            "volume": 10,
        }])
        source = pd.concat([older, self.df], ignore_index=True)

        result = aggregate_asof(
            source, "15m", "4h",
            self.start + 9 * 900000,
        )

        self.assertEqual(result["close"], 109)
        self.assertEqual(result["source_candles"], 9)

    def test_timestamp_above_int64_range_is_rejected(self):
        invalid = self.df.copy()
        invalid["timestamp"] = invalid["timestamp"].astype(object)
        invalid.loc[0, "timestamp"] = 2**63

        with self.assertRaisesRegex(ValueError, "int64 range"):
            aggregate_asof(
                invalid, "15m", "4h",
                self.start + 9 * 900000,
            )

    def test_duplicate_source_columns_are_rejected(self):
        invalid = self.df.copy()
        invalid["close_copy"] = invalid["close"]
        invalid = invalid.rename(columns={"close_copy": "close"})
        with self.assertRaisesRegex(ValueError, "columns must be unique"):
            aggregate_asof(
                invalid, "15m", "4h",
                self.start + 9 * 900000,
            )

    def test_non_dataframe_input_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "DataFrame"):
            aggregate_asof(
                [], "15m", "4h",
                self.start + 9 * 900000,
            )

    def test_rejects_negative_source_timestamps(self):
        invalid = self.df.copy()
        invalid.loc[0, "timestamp"] = -900000
        with self.assertRaisesRegex(ValueError, "non-negative integers"):
            aggregate_asof(
                invalid, "15m", "4h",
                self.start + 9 * 900000,
            )

if __name__ == "__main__":
    unittest.main(verbosity=2)
