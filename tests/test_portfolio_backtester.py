import unittest
import pandas as pd

from engines.portfolio_backtester import portfolio_backtest


def candles(signals, lows=None, opens=None, closes=None):
    n = len(signals)
    timestamps = [i * 900000 for i in range(n)]
    opens = opens or [100.0 + i for i in range(n)]
    closes = closes or [x + 0.5 for x in opens]
    lows = lows or [min(o, c) - 1.0 for o, c in zip(opens, closes)]
    highs = [max(o, c) + 1.0 for o, c in zip(opens, closes)]
    return pd.DataFrame({
        "timestamp": timestamps, "open": opens, "high": highs,
        "low": lows, "close": closes, "atr_14": [2.0] * n,
        "market_signal": signals,
    })


class PortfolioBacktesterTests(unittest.TestCase):
    def test_same_timestamp_signals_share_portfolio_risk_budget(self):
        result = portfolio_backtest({
            "BTC/USDT": candles(["BULLISH", "NEUTRAL", "NEUTRAL", "NEUTRAL"]),
            "ETH/USDT": candles(["BULLISH", "NEUTRAL", "NEUTRAL", "NEUTRAL"]),
        }, "15m", now_ms=4000000, max_portfolio_risk_percent=0.75)
        self.assertEqual(result["peak_concurrent_positions"], 1)
        self.assertEqual(result["trades_count"], 1)
        self.assertEqual(len(result["rejected"]), 1)
        self.assertIn("max_portfolio_risk", result["rejected"][0]["reasons"])

    def test_positions_overlap_across_multiple_candles(self):
        btc = candles(["BULLISH", "NEUTRAL", "NEUTRAL", "NEUTRAL", "NEUTRAL"])
        eth = candles(["NEUTRAL", "BULLISH", "NEUTRAL", "NEUTRAL", "NEUTRAL"])
        result = portfolio_backtest({
            "BTC/USDT": btc, "ETH/USDT": eth,
        }, "15m", now_ms=5000000, max_portfolio_risk_percent=2.0)
        self.assertGreaterEqual(result["peak_concurrent_positions"], 2)
        self.assertEqual(result["trades_count"], 2)
        btc_trade = next(t for t in result["trades"] if t["symbol"] == "BTC/USDT")
        self.assertGreaterEqual(btc_trade["holding_candles"], 2)
        self.assertEqual(btc_trade["exit_reason"], "end_of_data")

    def test_stop_is_checked_during_holding_period(self):
        data = candles(
            ["BULLISH", "NEUTRAL", "NEUTRAL", "NEUTRAL"],
            lows=[99, 98, 95, 99],
        )
        result = portfolio_backtest({"BTC/USDT": data}, "15m", now_ms=4000000)
        trade = result["trades"][0]
        self.assertEqual(trade["exit_reason"], "stop_loss")
        self.assertEqual(trade["exit_timestamp"], 1800000)
        self.assertEqual(trade["exit_price"], 97.0)

    def test_bearish_closed_signal_exits_at_following_open(self):
        data = candles(
            ["BULLISH", "BEARISH", "NEUTRAL", "NEUTRAL"],
            opens=[100, 101, 105, 106],
        )
        result = portfolio_backtest({"BTC/USDT": data}, "15m", now_ms=4000000)
        trade = result["trades"][0]
        self.assertEqual(trade["exit_reason"], "bearish_signal")
        self.assertEqual(trade["exit_timestamp"], 1800000)
        self.assertEqual(trade["exit_price"], 105.0)

    def test_open_position_consumes_slot_at_later_timestamp(self):
        btc = candles(["BULLISH", "NEUTRAL", "NEUTRAL", "NEUTRAL"])
        eth = candles(["NEUTRAL", "BULLISH", "NEUTRAL", "NEUTRAL"])
        result = portfolio_backtest({
            "BTC/USDT": btc, "ETH/USDT": eth,
        }, "15m", now_ms=4000000, max_open_positions=1,
            max_portfolio_risk_percent=2.0)
        self.assertEqual(result["trades_count"], 1)
        self.assertEqual(result["rejected"][0]["symbol"], "ETH/USDT")
        self.assertIn("max_open_positions", result["rejected"][0]["reasons"])

    def test_open_position_risk_blocks_later_candidate(self):
        btc = candles(["BULLISH", "NEUTRAL", "NEUTRAL", "NEUTRAL"])
        eth = candles(["NEUTRAL", "BULLISH", "NEUTRAL", "NEUTRAL"])
        result = portfolio_backtest({
            "BTC/USDT": btc, "ETH/USDT": eth,
        }, "15m", now_ms=4000000, max_open_positions=5,
            max_portfolio_risk_percent=0.75)
        self.assertEqual(result["trades_count"], 1)
        self.assertEqual(result["rejected"][0]["symbol"], "ETH/USDT")
        self.assertIn("max_portfolio_risk", result["rejected"][0]["reasons"])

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

    def test_equity_curve_marks_open_positions_to_market(self):
        data = candles(
            ["BULLISH", "NEUTRAL", "NEUTRAL", "NEUTRAL"],
            opens=[100, 101, 102, 103],
            closes=[100.5, 110, 105, 100],
        )
        result = portfolio_backtest({"BTC/USDT": data}, "15m", now_ms=4000000)
        by_timestamp = {point["timestamp"]: point["equity"] for point in result["equity_curve"] if point["timestamp"] is not None}
        self.assertGreater(by_timestamp[900000], 1000.0)
        self.assertGreater(result["max_drawdown_pct"], 0.0)
        self.assertAlmostEqual(result["final_equity"], result["final_capital"])

    def test_spot_entries_cannot_exceed_available_quote_cash(self):
        data = candles(["BULLISH", "NEUTRAL", "NEUTRAL", "NEUTRAL"])
        result = portfolio_backtest(
            {
                "BTC/USDT": data,
                "ETH/USDT": data.copy(),
                "SOL/USDT": data.copy(),
            },
            "15m",
            now_ms=4000000,
            risk_per_trade_percent=100.0,
            max_portfolio_risk_percent=100.0,
            max_position_percent=40.0,
            max_open_positions=5,
        )
        self.assertEqual(result["peak_concurrent_positions"], 2)
        self.assertEqual(result["trades_count"], 2)
        self.assertTrue(any(
            "insufficient_available_cash" in item["reasons"]
            for item in result["rejected"]
        ))
        self.assertLessEqual(
            sum(trade["entry_cost"] for trade in result["trades"]),
            1000.0 + 1e-9,
        )
        self.assertAlmostEqual(
            result["final_capital"],
            1000.0 + sum(trade["pnl"] for trade in result["trades"]),
        )

    def test_current_candle_close_cannot_inflate_same_timestamp_entry_sizing(self):
        btc = candles(
            ["BULLISH", "NEUTRAL", "NEUTRAL", "NEUTRAL"],
            opens=[100.0, 101.0, 102.0, 103.0],
            closes=[100.5, 101.5, 1000.0, 103.5],
        )
        eth = candles(
            ["NEUTRAL", "BULLISH", "NEUTRAL", "NEUTRAL"],
            opens=[100.0, 101.0, 102.0, 103.0],
            closes=[100.5, 101.5, 102.5, 103.5],
        )
        result = portfolio_backtest(
            {"BTC/USDT": btc, "ETH/USDT": eth},
            "15m",
            now_ms=4000000,
            risk_per_trade_percent=100.0,
            max_portfolio_risk_percent=100.0,
            max_position_percent=40.0,
            max_open_positions=5,
        )
        eth_trade = next(
            (trade for trade in result["trades"] if trade["symbol"] == "ETH/USDT"),
            None,
        )
        self.assertIsNotNone(eth_trade, "ETH entry must not be rejected using BTC's future close")
        self.assertAlmostEqual(eth_trade["position_notional"], 400.0, delta=1.0)
        self.assertEqual(result["peak_concurrent_positions"], 2)

    def test_trade_accounts_for_fees_slippage_and_equity(self):
        result = portfolio_backtest({
            "BTC/USDT": candles(["BULLISH", "NEUTRAL", "NEUTRAL"]),
        }, "15m", now_ms=3000000)
        trade = result["trades"][0]
        self.assertGreater(trade["fees_paid"], 0)
        self.assertGreater(trade["holding_candles"], 1)
        self.assertEqual(result["open_positions_at_end"], 0)
        self.assertAlmostEqual(result["final_capital"], 1000.0 + trade["pnl"])
        self.assertEqual(trade["exit_reason"], "end_of_data")


if __name__ == "__main__":
    unittest.main()
