import unittest
from unittest.mock import patch

import pandas as pd

import dashboard.app as dashboard


class DashboardTests(unittest.TestCase):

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
