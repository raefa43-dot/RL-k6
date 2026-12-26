import unittest
import pandas as pd

from engines.portfolio_backtester import portfolio_backtest


def candles(signals):
    return pd.DataFrame({
        "timestamp": [0, 900000, 1800000, 2700000],
        "open": [100.0, 100.0, 101.0, 102.0],
        "high": [101.0, 102.0, 103.0, 103.0],
        "low": [99.0, 99.0, 100.0, 101.0],
        "close": [100.0, 101.0, 102.0, 102.0],
        "atr_14": [2.0, 2.0, 2.0, 2.0],
        "market_signal": signals,
    })


class PortfolioBacktesterTests(unittest.TestCase):
    def test_same_timestamp_signals_share_portfolio_risk_budget(self):
        result = portfolio_backtest({
            "BTC/USDT": candles(["BULLISH", "NEUTRAL", "NEUTRAL", "NEUTRAL"]),
            "ETH/USDT": candles(["BULLISH", "NEUTRAL", "NEUTRAL", "NEUTRAL"]),
        }, "15m", now_ms=4000000, max_portfolio_risk_percent=1.0)
        self.assertEqual(result["peak_concurrent_positions"], 1)
        self.assertEqual(result["trades_count"], 1)
        self.assertEqual(len(result["rejected"]), 1)
        self.assertIn("max_portfolio_risk", result["rejected"][0]["reasons"])
        self.assertLessEqual(sum(t["planned_stop_risk"] for t in result["trades"]), 10.0)

    def test_open_position_count_limit_is_applied_to_concurrent_batch(self):
        result = portfolio_backtest({
            "BTC/USDT": candles(["BULLISH", "NEUTRAL", "NEUTRAL", "NEUTRAL"]),
            "ETH/USDT": candles(["BULLISH", "NEUTRAL", "NEUTRAL", "NEUTRAL"]),
            "SOL/USDT": candles(["BULLISH", "NEUTRAL", "NEUTRAL", "NEUTRAL"]),
        }, "15m", now_ms=4000000, max_open_positions=2)
        self.assertEqual(result["peak_concurrent_positions"], 2)
        self.assertEqual(result["trades_count"], 2)
        self.assertEqual(len(result["rejected"]), 1)
        self.assertIn("max_open_positions", result["rejected"][0]["reasons"])

    def test_duplicate_normalized_symbols_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate normalized"):
            portfolio_backtest({
                "BTC/USDT": candles(["NEUTRAL"] * 4),
                "btc/usdt": candles(["NEUTRAL"] * 4),
            }, "15m", now_ms=4000000)

    def test_invalid_ohlc_is_rejected(self):
        data = candles(["NEUTRAL"] * 4)
        data.loc[1, "low"] = 200
        with self.assertRaisesRegex(ValueError, "invalid OHLC"):
            portfolio_backtest({"BTC/USDT": data}, "15m", now_ms=4000000)

    def test_neutral_market_has_no_trades(self):
        result = portfolio_backtest({
            "BTC/USDT": candles(["NEUTRAL"] * 4),
        }, "15m", now_ms=4000000)
        self.assertEqual(result["trades_count"], 0)
        self.assertEqual(result["final_capital"], 1000.0)


if __name__ == "__main__":
    unittest.main()
