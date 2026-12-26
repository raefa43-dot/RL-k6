import unittest

import pandas as pd

from engines.backtester import backtest


class BacktesterTests(unittest.TestCase):
    def make_candles(self):
        return pd.DataFrame({
            "timestamp": [0, 900000, 1800000, 2700000],
            "open": [100, 100, 110, 100],
            "high": [101, 111, 111, 101],
            "low": [99, 98, 99, 99],
            "close": [100, 110, 100, 100],
            "atr_14": [2.0, 2.0, 2.0, 2.0],
            "market_signal": ["BULLISH", "BEARISH", "NEUTRAL", "BULLISH"],
        })

    def test_risk_sizing_caps_notional_and_respects_risk_budget(self):
        result = backtest(
            self.make_candles(), "15m", initial_capital=1000, now_ms=4000000
        )
        trade = result["trades"][0]
        self.assertEqual(result["trades_count"], 1)
        self.assertEqual(trade["entry_timestamp"], 900000)
        self.assertEqual(trade["entry_price"], 100)
        self.assertAlmostEqual(trade["risk_budget"], 5.0)
        self.assertLess(trade["position_notional"], 125.0)
        self.assertGreater(trade["position_notional"], 100.0)
        self.assertLessEqual(trade["planned_stop_risk"], trade["risk_budget"] + 1e-9)
        self.assertAlmostEqual(trade["stop_loss_price"], 96.0)
        self.assertGreater(result["final_capital"], 1000)
        self.assertEqual(len(result["equity_curve"]), 2)


    def test_max_position_exposure_cap_is_enforced(self):
        result = backtest(
            self.make_candles(), "15m", now_ms=4000000,
            risk_per_trade_percent=0.5,
            stop_loss_atr_multiple=0.01,
            max_position_percent=25.0,
        )
        trade = result["trades"][0]
        self.assertAlmostEqual(trade["position_notional"], 250.0)
        self.assertLessEqual(trade["planned_stop_risk"], trade["risk_budget"])

    def test_atr_stop_loss_is_triggered_by_next_candle_low(self):
        data = self.make_candles()
        data.loc[1, "low"] = 95.0
        result = backtest(data, "15m", now_ms=4000000)
        trade = result["trades"][0]
        self.assertEqual(trade["exit_reason"], "stop_loss")
        self.assertEqual(trade["exit_price"], 96.0)
        self.assertLess(trade["pnl"], 0)
        self.assertGreater(result["final_capital"], 990)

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

    def test_signal_requires_valid_atr(self):
        data = self.make_candles()
        data.loc[0, "atr_14"] = float("nan")
        with self.assertRaisesRegex(ValueError, "valid positive atr_14"):
            backtest(data, "15m", now_ms=4000000)

    def test_invalid_ohlc_range_is_rejected(self):
        data = self.make_candles()
        data.loc[1, "low"] = 120
        with self.assertRaisesRegex(ValueError, "Invalid OHLC"):
            backtest(data, "15m", now_ms=4000000)

    def test_invalid_risk_parameters_are_rejected(self):
        for kwargs in (
            {"risk_per_trade_percent": 0},
            {"risk_per_trade_percent": 101},
            {"stop_loss_atr_multiple": 0},
            {"max_position_percent": 101},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                backtest(self.make_candles(), "15m", now_ms=4000000, **kwargs)

    def test_empty_trading_history_has_zero_metrics(self):
        data = self.make_candles()
        data["market_signal"] = "NEUTRAL"
        result = backtest(data, "15m", now_ms=4000000)
        self.assertEqual(result["trades_count"], 0)
        self.assertEqual(result["win_rate_pct"], 0)
        self.assertEqual(result["final_capital"], 1000)


if __name__ == "__main__":
    unittest.main()
