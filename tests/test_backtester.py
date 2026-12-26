import unittest
import pandas as pd
from engines.backtester import backtest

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
        self.assertEqual(result["trades_count"], 1)
        self.assertEqual(result["trades"][0]["entry_timestamp"], 900000)
        self.assertEqual(result["trades"][0]["entry_price"], 100)
        self.assertEqual(len(result["equity_curve"]), 2)
        self.assertGreater(result["final_capital"], 1000)
        self.assertGreaterEqual(result["max_drawdown_pct"], 0)
    def test_open_candle_is_filtered_before_signals_are_used(self):
        result = backtest(self.make_candles(), "15m", now_ms=2700000)
        self.assertEqual(result["trades_count"], 1)
        self.assertNotEqual(result["trades"][-1]["signal_timestamp"], 2700000)
    def test_bearish_signals_are_ignored_in_spot_mode(self):
        data = self.make_candles()
        data["market_signal"] = ["BEARISH", "NEUTRAL", "NEUTRAL", "NEUTRAL"]
        result = backtest(data, "15m", now_ms=4000000)
        self.assertEqual(result["trades_count"], 0)
        self.assertEqual(result["final_capital"], 1000)

    def test_short_simulation_requires_explicit_opt_in(self):
        data = self.make_candles()
        data["market_signal"] = ["BEARISH", "NEUTRAL", "NEUTRAL", "NEUTRAL"]
        result = backtest(data, "15m", now_ms=4000000, allow_short=True)
        self.assertEqual(result["trades_count"], 1)
        self.assertEqual(result["trades"][0]["side"], "short")

    def test_allow_short_must_be_boolean(self):
        with self.assertRaisesRegex(TypeError, "allow_short"):
            backtest(self.make_candles(), "15m", now_ms=4000000, allow_short=1)

    def test_empty_trading_history_has_zero_metrics(self):
        data = self.make_candles()
        data["market_signal"] = "NEUTRAL"
        result = backtest(data, "15m", now_ms=4000000)
        self.assertEqual(result["trades_count"], 0)
        self.assertEqual(result["win_rate_pct"], 0)
        self.assertEqual(result["final_capital"], 1000)

if __name__ == "__main__":
    unittest.main()
