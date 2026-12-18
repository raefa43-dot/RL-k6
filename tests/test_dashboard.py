import unittest
from unittest.mock import patch

import pandas as pd

import dashboard.app as dashboard


class DashboardTests(unittest.TestCase):
    def test_market_api_exposes_integrated_signal_and_backtest(self):
        enriched = pd.DataFrame([{
            "timestamp": 1_800_000_000_000,
            "close": 101.0,
            "market_regime": "TREND",
            "trend_regime": "UPTREND",
            "volatility_regime": "NORMAL",
            "trend_strength": 0.7,
            "rsi_14": 55.0,
            "atr_pct": 0.01,
            "market_signal": "BULLISH",
            "signal_score": 0.42,
            "signal_strength": "MODERATE",
            "signal_status": "OK",
        }])
        analysis = {
            "enriched": enriched,
            "backtest_status": "ok",
            "backtest": {
                "final_capital": 1002.0,
                "total_return_pct": 0.2,
                "trades_count": 1,
                "win_rate_pct": 100.0,
                "max_drawdown_pct": 0.0,
            },
            "performance": {
                "profit_factor": float("inf"),
                "expectancy_per_trade": 2.0,
                "max_consecutive_losses": 0,
            },
        }
        with patch.object(dashboard, "SYMBOLS", ["BTC/USDT"]), \
             patch.object(dashboard, "load_candles", return_value=pd.DataFrame()), \
             patch.object(dashboard, "analyze_market", return_value=analysis):
            response = dashboard.app.test_client().get("/api/market?timeframe=15m")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["successful_symbols"], 1)
        result = response.json["results"][0]
        self.assertEqual(result["market_signal"], "BULLISH")
        self.assertEqual(result["backtest"]["trades_count"], 1)
        self.assertIsNone(result["performance"]["profit_factor"])

    def test_market_api_rejects_unsupported_timeframe(self):
        response = dashboard.app.test_client().get("/api/market?timeframe=1d")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json["status"], "error")


if __name__ == "__main__":
    unittest.main()
