import math
import unittest
from unittest.mock import patch

import pandas as pd

from data import run_market


class MarketSnapshotEngineIntegrationTests(unittest.TestCase):
    def test_market_result_includes_signal_backtest_and_performance(self):
        timeframe = "15m"
        interval = 15 * 60 * 1000
        count = 360
        base = (1_800_000_000_000 // interval) * interval
        timestamps = [base + i * interval for i in range(count)]
        closes = [
            100.0 + i * 0.025 + math.sin(i / 5.0) * 1.5
            for i in range(count)
        ]
        opens = [closes[i - 1] if i else closes[i] - 0.1 for i in range(count)]
        candles = pd.DataFrame({
            "timestamp": timestamps,
            "open": opens,
            "high": [max(opens[i], closes[i]) + 0.5 for i in range(count)],
            "low": [min(opens[i], closes[i]) - 0.5 for i in range(count)],
            "close": closes,
            "volume": [100.0 + (i % 17) for i in range(count)],
        })
        fixed_now = (timestamps[-1] + interval + 1) / 1000

        with patch.object(run_market, "load_candles", return_value=candles), \
             patch("data.candle_time.time.time", return_value=fixed_now):
            result = run_market._market_result("BTC/USDT", timeframe)

        self.assertIn(result["signal_status"], {"OK", "INSUFFICIENT_DATA"})
        self.assertIn(result["market_signal"], {"BULLISH", "BEARISH", "NEUTRAL", "INSUFFICIENT_DATA"})
        self.assertIn("signal_score", result)
        self.assertEqual(result["timeframe_sync"]["status"], "base_timeframe")
        self.assertIn("backtest", result)
        self.assertIn("performance", result)
        self.assertIn("trades_count", result["backtest"])
        self.assertIn("max_consecutive_losses", result["performance"])
        self.assertIn("win_rate_pct", result["performance"])
        self.assertIn("gross_profit", result["performance"])
        self.assertIn("risk_per_trade_percent", result["backtest"])
        self.assertIn("stop_loss_atr_multiple", result["backtest"])
        self.assertTrue(
            result["performance"]["profit_factor"] is None
            or math.isfinite(result["performance"]["profit_factor"])
        )


if __name__ == "__main__":
    unittest.main()
