import unittest
from datetime import datetime, timezone

from engines.market_indicators import (
    calculate_relative_strength,
    parse_fear_greed,
)


class FearGreedTests(unittest.TestCase):
    def test_parses_fresh_index(self):
        now = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)
        payload = {"data": [{
            "value": "24", "value_classification": "Extreme Fear",
            "timestamp": str(int(now.timestamp())),
        }]}
        result = parse_fear_greed(payload, now=now)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["value"], 24)
        self.assertEqual(result["classification"], "Extreme Fear")

    def test_marks_old_index_stale(self):
        now = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)
        old = int(now.timestamp()) - 49 * 3600
        result = parse_fear_greed({"data": [{
            "value": "72", "value_classification": "Greed",
            "timestamp": str(old),
        }]}, now=now)
        self.assertEqual(result["status"], "stale")

    def test_rejects_invalid_index_values_and_future_timestamps(self):
        now = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)
        for value in ("101", "-1", "1.5", True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_fear_greed({"data": [{
                    "value": value, "value_classification": "Greed",
                    "timestamp": str(int(now.timestamp())),
                }]}, now=now)
        with self.assertRaisesRegex(ValueError, "future"):
            parse_fear_greed({"data": [{
                "value": "50", "value_classification": "Neutral",
                "timestamp": str(int(now.timestamp()) + 600),
            }]}, now=now)

    def test_rejects_fractional_timestamp_and_naive_now(self):
        now = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)
        with self.assertRaisesRegex(ValueError, "timestamp"):
            parse_fear_greed({"data": [{
                "value": "50", "value_classification": "Neutral",
                "timestamp": str(int(now.timestamp())) + ".5",
            }]}, now=now)
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            parse_fear_greed({"data": [{
                "value": "50", "value_classification": "Neutral",
                "timestamp": str(int(now.timestamp())),
            }]}, now=datetime(2026, 12, 18, 12))


class RelativeStrengthTests(unittest.TestCase):
    @staticmethod
    def candles(start, closes, step=900000):
        return [{"timestamp": start + i * step, "close": close}
                for i, close in enumerate(closes)]

    def test_compares_asset_return_against_btc_on_common_timestamps(self):
        start = 1_700_000_000_000
        btc = self.candles(start, [100, 101, 102, 103, 104, 105])
        eth = self.candles(start, [50, 51, 52, 53, 54, 60])
        rows = [
            {"symbol": "BTC/USDT", "timeframe": "15m", "status": "ok", "candles": btc},
            {"symbol": "ETH/USDT", "timeframe": "15m", "status": "ok", "candles": eth},
        ]
        result = calculate_relative_strength(rows, lookback=5)
        eth_result = next(item for item in result if item["symbol"] == "ETH/USDT")
        self.assertEqual(eth_result["status"], "ok")
        self.assertEqual(eth_result["direction"], "outperforming")
        self.assertGreater(eth_result["relative_return_pct"], 0)
        self.assertEqual(eth_result["benchmark_return_pct"], 5.0)

    def test_uses_timestamp_intersection_and_reports_insufficient_data(self):
        start = 1_700_000_000_000
        btc = self.candles(start, [100, 101, 102, 103, 104, 105])
        eth = self.candles(start + 900000, [50, 51, 52, 53, 54])
        rows = [
            {"symbol": "BTC/USDT", "timeframe": "1h", "status": "ok", "candles": btc},
            {"symbol": "ETH/USDT", "timeframe": "1h", "status": "ok", "candles": eth},
        ]
        result = calculate_relative_strength(rows, lookback=5)
        eth_result = next(item for item in result if item["symbol"] == "ETH/USDT")
        self.assertEqual(eth_result["status"], "insufficient_data")

    def test_rejects_invalid_lookback(self):
        with self.assertRaises(ValueError):
            calculate_relative_strength([], lookback=True)

    def test_requires_healthy_benchmark(self):
        start = 1_700_000_000_000
        rows = [
            {"symbol": "BTC/USDT", "timeframe": "15m", "status": "stale",
             "candles": self.candles(start, [100, 101, 102])},
            {"symbol": "ETH/USDT", "timeframe": "15m", "status": "ok",
             "candles": self.candles(start, [50, 51, 52])},
        ]
        result = calculate_relative_strength(rows, lookback=2)
        self.assertEqual(result[0]["status"], "insufficient_data")

    def test_rejects_ambiguous_duplicate_and_fractional_timestamps(self):
        start = 1_700_000_000_000
        btc = self.candles(start, [100, 101, 102])
        btc[1]["timestamp"] = str(start + 900000) + ".5"
        eth = self.candles(start, [50, 51, 52])
        rows = [
            {"symbol": "BTC/USDT", "timeframe": "15m", "status": "ok", "candles": btc},
            {"symbol": "ETH/USDT", "timeframe": "15m", "status": "ok", "candles": eth},
        ]
        self.assertEqual(calculate_relative_strength(rows, lookback=2)[0]["status"], "insufficient_data")
        btc = self.candles(start, [100, 101, 102])
        btc[2]["timestamp"] = btc[1]["timestamp"]
        rows[0]["candles"] = btc
        self.assertEqual(calculate_relative_strength(rows, lookback=2)[0]["status"], "insufficient_data")

    def test_duplicate_market_result_keys_are_not_silently_overwritten(self):
        start = 1_700_000_000_000
        rows = [
            {"symbol": "BTC/USDT", "timeframe": "15m", "status": "ok",
             "candles": self.candles(start, [100, 101, 102])},
            {"symbol": "BTC/USDT", "timeframe": "15m", "status": "ok",
             "candles": self.candles(start, [100, 101, 102])},
            {"symbol": "ETH/USDT", "timeframe": "15m", "status": "ok",
             "candles": self.candles(start, [50, 51, 52])},
        ]
        result = calculate_relative_strength(rows, lookback=2)
        self.assertEqual(result[0]["status"], "insufficient_data")


if __name__ == "__main__":
    unittest.main()
