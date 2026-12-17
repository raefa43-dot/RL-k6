import unittest

import pandas as pd

from engines.backtester import backtest
from data.candle_time import filter_closed_candles


class BacktesterTests(unittest.TestCase):
    def make_candles(self):
        return pd.DataFrame({
            "timestamp": [0, 900000, 1800000, 2700000],
            "open": [100, 100, 110, 100],
            "close": [100, 110, 100, 100],
            "market_signal": ["BULLISH", "BEARISH", "NEUTRAL", "BULLISH"],
        })

    def test_trades_execute_after_closed_signal_candle_and_report_metrics(self):
        result = backtest(self.make_candles(), "15m", initial_capital=1000, now_ms=4000000)
        self.assertEqual(result["trades_count"], 2)
        self.assertEqual(result["trades"][0]["entry_timestamp"], 900000)
        self.assertEqual(result["trades"][0]["entry_price"], 100)
        self.assertEqual(len(result["equity_curve"]), 3)
        self.assertGreater(result["final_capital"], 1000)
        self.assertGreaterEqual(result["max_drawdown_pct"], 0)
        self.assertFalse(result["account_ruined"])

    def test_open_candle_is_filtered_before_signals_are_used(self):
        result = backtest(self.make_candles(), "15m", now_ms=2700000)
        self.assertEqual(result["trades_count"], 2)
        self.assertNotEqual(result["trades"][-1]["signal_timestamp"], 2700000)

    def test_empty_trading_history_has_zero_metrics(self):
        data = self.make_candles()
        data["market_signal"] = "NEUTRAL"
        result = backtest(data, "15m", now_ms=4000000)
        self.assertEqual(result["trades_count"], 0)
        self.assertEqual(result["win_rate_pct"], 0)
        self.assertEqual(result["final_capital"], 1000)

    def test_catastrophic_short_loss_cannot_create_negative_equity(self):
        data = pd.DataFrame({
            "timestamp": [0, 900000],
            "open": [100.0, 100.0],
            "close": [100.0, 1000.0],
            "market_signal": ["BEARISH", "NEUTRAL"],
        })
        result = backtest(data, "15m", initial_capital=1000, now_ms=2000000)
        self.assertEqual(result["final_capital"], 0.0)
        self.assertEqual(result["trades"][0]["pnl"], -1000.0)
        self.assertEqual(result["trades"][0]["return_pct"], -100.0)
        self.assertEqual(result["max_drawdown_pct"], 100.0)
        self.assertTrue(result["account_ruined"])
        self.assertEqual(len(result["equity_curve"]), 2)

    def test_boolean_prices_are_rejected(self):
        data = self.make_candles()
        data["open"] = data["open"].astype(object)
        data.loc[1, "open"] = True
        with self.assertRaisesRegex(ValueError, "boolean"):
            backtest(data, "15m", now_ms=4000000)

    def test_closed_candle_filter_rejects_boolean_and_fractional_timestamps(self):
        data = self.make_candles()
        data["timestamp"] = data["timestamp"].astype(object)
        data.loc[1, "timestamp"] = True
        with self.assertRaisesRegex(ValueError, "boolean"):
            filter_closed_candles(data, "15m", now_ms=4000000)

        data = self.make_candles()
        data["timestamp"] = data["timestamp"].astype(object)
        data.loc[1, "timestamp"] = 900000.5
        with self.assertRaisesRegex(ValueError, "non-negative integers"):
            filter_closed_candles(data, "15m", now_ms=4000000)


if __name__ == "__main__":
    unittest.main()
