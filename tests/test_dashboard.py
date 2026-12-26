import unittest
from unittest.mock import patch

import pandas as pd

import dashboard.app as dashboard


class DashboardTests(unittest.TestCase):


    def test_candles_api_returns_only_closed_stored_candles(self):
        interval = 15 * 60 * 1000
        base = (1_800_000_000_000 // interval) * interval
        fixed_now = base + 60_000
        candles = pd.DataFrame({
            "timestamp": [base - 3 * interval, base - 2 * interval,
                          base - interval, base],
            "open": [100.0] * 4,
            "high": [102.0] * 4,
            "low": [99.0] * 4,
            "close": [101.0] * 4,
            "volume": [10.0] * 4,
        })
        with patch.object(dashboard, "load_candles", return_value=candles), \\
             patch("data.candle_time.time.time", return_value=fixed_now / 1000):
            response = dashboard.app.test_client().get(
                "/api/candles?symbol=BTC%2FUSDT&timeframe=15m&limit=500"
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["source"], "local_storage")
        self.assertEqual(response.json["count"], 3)
        self.assertEqual(response.json["candles"][-1]["timestamp"], base - interval)
        self.assertFalse(response.json["live_orders"])

    def test_candles_api_rejects_unknown_symbol(self):
        response = dashboard.app.test_client().get(
            "/api/candles?symbol=UNKNOWN%2FUSDT&timeframe=15m"
        )
        self.assertEqual(response.status_code, 400)

    def test_candles_api_rejects_invalid_limit(self):
        response = dashboard.app.test_client().get(
            "/api/candles?symbol=BTC%2FUSDT&timeframe=15m&limit=501"
        )
        self.assertEqual(response.status_code, 400)

    def test_market_api_excludes_open_candle(self):
        interval = 15 * 60 * 1000
        base = (1_800_000_000_000 // interval) * interval
        fixed_now = base + 60_000

        timestamps = [
            base - 3 * interval,
            base - 2 * interval,
            base - interval,
            base,
        ]

        candles = pd.DataFrame({
            "timestamp": timestamps,
            "open": [100.0] * 4,
            "high": [102.0] * 4,
            "low": [99.0] * 4,
            "close": [101.0] * 4,
            "volume": [10.0] * 4,
        })

        captured = {}

        def fake_build_features(df, timeframe):
            captured["timestamps"] = df["timestamp"].tolist()
            return pd.DataFrame([{
                "timestamp": int(df.iloc[-1]["timestamp"]),
                "close": 101.0,
            }])

        def fake_classify_market(features):
            return pd.DataFrame([{
                "timestamp": features.iloc[-1]["timestamp"],
                "close": 101.0,
                "market_regime": "TREND",
                "trend_regime": "UP",
                "volatility_regime": "NORMAL",
                "trend_strength": 0.7,
                "rsi_14": 55.0,
                "atr_pct": 0.01,
            }])

        with patch.object(dashboard, "SYMBOLS", ["BTC/USDT"]), \
             patch.object(dashboard, "load_candles", return_value=candles), \
             patch.object(
                 dashboard, "build_features",
                 side_effect=fake_build_features
             ), \
             patch.object(
                 dashboard, "classify_market",
                 side_effect=fake_classify_market
             ), \
             patch(
                 "data.candle_time.time.time",
                 return_value=fixed_now / 1000
             ):

            response = dashboard.app.test_client().get(
                "/api/market?timeframe=15m"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(captured["timestamps"], timestamps[:3])
        self.assertEqual(
            response.json["results"][0]["timestamp"],
            timestamps[2]
        )


if __name__ == "__main__":
    unittest.main()
