import unittest

from data.candle_validator import TIMEFRAME_MS
from data.pipeline import _data_freshness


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

    def test_freshness_is_unknown_without_exchange_clock(self):
        result = _data_freshness(object(), "15m", 9 * self.interval)
        self.assertEqual(result["status"], "unknown")
        self.assertIsNone(result["age_intervals"])


if __name__ == "__main__":
    unittest.main()
