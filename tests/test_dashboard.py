import unittest
from unittest.mock import patch

import pandas as pd

import dashboard.app as dashboard


class DashboardTests(unittest.TestCase):

    def forecast_candles(self, count=300):
        interval = 15 * 60 * 1000
        base = (1_800_000_000_000 // interval) * interval
        timestamps = [base + i * interval for i in range(count)]
        closes = [
            100.0 + i * 0.025 + __import__("math").sin(i / 5)
            for i in range(count)
        ]
        opens = [
            closes[i - 1] if i else closes[i] - 0.1
            for i in range(count)
        ]
        return pd.DataFrame({
            "timestamp": timestamps,
            "open": opens,
            "high": [max(opens[i], closes[i]) + 0.5 for i in range(count)],
            "low": [min(opens[i], closes[i]) - 0.5 for i in range(count)],
            "close": closes,
            "volume": [100.0 + (i % 13) for i in range(count)],
        }), (timestamps[-1] + interval + 1) / 1000



    def test_gauges_api_returns_values_from_closed_candles(self):
        candles, fixed_now = self.forecast_candles(count=300)
        with patch.object(dashboard, "load_candles", return_value=candles), \
             patch("data.candle_time.time.time", return_value=fixed_now):
            response = dashboard.app.test_client().get(
                "/api/gauges?symbol=BTC%2FUSDT&timeframe=15m"
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["status"], "ok")
        self.assertEqual(response.json["source"], "closed_local_candles")
        self.assertEqual(response.json["symbol"], "BTC/USDT")
        self.assertIn("price", response.json["selected"])
        self.assertIn("value", response.json["compare"])
        self.assertFalse(response.json["live_orders"])
        self.assertFalse(response.json["paper_trading"])

    def test_gauges_api_rejects_unsupported_pair(self):
        response = dashboard.app.test_client().get(
            "/api/gauges?symbol=ETH%2FUSDT&timeframe=15m"
        )
        self.assertEqual(response.status_code, 400)


    def test_gauges_api_rejects_unsupported_timeframe(self):
        response = dashboard.app.test_client().get(
            "/api/gauges?symbol=BTC%2FUSDT&timeframe=1m"
        )
        self.assertEqual(response.status_code, 400)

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
        with patch.object(dashboard, "load_candles", return_value=candles), \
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


    def test_quant_api_returns_real_engine_values(self):
        interval = 15 * 60 * 1000
        count = 160
        base = (1_800_000_000_000 // interval) * interval
        timestamps = [base - (count - 1 - i) * interval for i in range(count)]
        closes = [100.0 + i * 0.08 + __import__("math").sin(i / 4) for i in range(count)]
        opens = [closes[i - 1] if i else closes[i] - 0.1 for i in range(count)]
        candles = pd.DataFrame({
            "timestamp": timestamps,
            "open": opens,
            "high": [max(opens[i], closes[i]) + 0.4 for i in range(count)],
            "low": [min(opens[i], closes[i]) - 0.4 for i in range(count)],
            "close": closes,
            "volume": [100.0 + (i % 11) for i in range(count)],
        })
        fixed_now = (base + interval + 1) / 1000
        with patch.object(dashboard, "load_candles", return_value=candles), \
             patch("data.candle_time.time.time", return_value=fixed_now):
            response = dashboard.app.test_client().get(
                "/api/quant?symbol=BTC%2FUSDT&timeframe=15m"
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["source"], "local_storage")
        self.assertEqual(response.json["timestamp"], timestamps[-1])
        self.assertIsNotNone(response.json["rsi"])
        self.assertIsNotNone(response.json["macd"])
        self.assertEqual(response.json["signal_status"], "OK")
        self.assertIn(response.json["signal"], ["BULLISH", "BEARISH", "NEUTRAL"])
        self.assertFalse(response.json["live_orders"])
        self.assertFalse(response.json["paper_trading"])

    def test_quant_api_reports_warmup_without_fabricating_signal(self):
        interval = 15 * 60 * 1000
        count = 40
        base = (1_800_000_000_000 // interval) * interval
        timestamps = [base - (count - 1 - i) * interval for i in range(count)]
        closes = [100.0 + i * 0.1 for i in range(count)]
        candles = pd.DataFrame({
            "timestamp": timestamps,
            "open": [value - 0.05 for value in closes],
            "high": [value + 0.5 for value in closes],
            "low": [value - 0.5 for value in closes],
            "close": closes,
            "volume": [100.0] * count,
        })
        fixed_now = (base + interval + 1) / 1000
        with patch.object(dashboard, "load_candles", return_value=candles), \
             patch("data.candle_time.time.time", return_value=fixed_now):
            response = dashboard.app.test_client().get(
                "/api/quant?symbol=BTC%2FUSDT&timeframe=15m"
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["status"], "insufficient_data")
        self.assertEqual(response.json["signal_status"], "INSUFFICIENT_DATA")
        self.assertEqual(response.json["signal"], "INSUFFICIENT_DATA")
        self.assertIsNone(response.json["signal_score"])

    def test_quant_api_returns_service_unavailable_without_closed_candles(self):
        empty = pd.DataFrame(columns=[
            "timestamp", "open", "high", "low", "close", "volume"
        ])
        with patch.object(dashboard, "load_candles", return_value=empty):
            response = dashboard.app.test_client().get(
                "/api/quant?symbol=BTC%2FUSDT&timeframe=15m"
            )
        self.assertEqual(response.status_code, 503)


    def test_forecast_api_returns_prediction_and_model_probability(self):
        from engines.forecast_dataset import NUMERIC_FEATURES, CATEGORICAL_FEATURES

        candles, fixed_now = self.forecast_candles()

        class FakeModel:
            feature_columns_ = NUMERIC_FEATURES + CATEGORICAL_FEATURES
            classes_ = ["DOWN", "NEUTRAL", "UP"]

            def predict_proba(self, features):
                self.received_columns = list(features.columns)
                return [[0.10, 0.20, 0.70]]

        model = FakeModel()
        with patch.object(dashboard, "load_candles", return_value=candles), \
             patch.object(dashboard, "load_model", return_value=model), \
             patch("data.candle_time.time.time", return_value=fixed_now):
            response = dashboard.app.test_client().get(
                "/api/forecast?symbol=BTC%2FUSDT&timeframe=15m"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["status"], "ok")
        self.assertEqual(response.json["source"], "trained_model")
        self.assertEqual(response.json["forecast"], "UP")
        self.assertAlmostEqual(response.json["confidence"], 0.70)
        self.assertEqual(response.json["horizon"], 20)
        self.assertEqual(
            response.json["confidence_type"],
            "uncalibrated_class_probability",
        )
        self.assertEqual(model.received_columns, model.feature_columns_)
        self.assertFalse(response.json["live_orders"])
        self.assertFalse(response.json["paper_trading"])

    def test_forecast_api_reports_model_not_trained(self):
        candles, fixed_now = self.forecast_candles()
        with patch.object(dashboard, "load_candles", return_value=candles), \
             patch.object(
                 dashboard, "load_model", side_effect=FileNotFoundError
             ), \
             patch("data.candle_time.time.time", return_value=fixed_now):
            response = dashboard.app.test_client().get(
                "/api/forecast?symbol=BTC%2FUSDT&timeframe=15m"
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json["status"], "model_not_trained")
        self.assertIsNone(response.json["forecast"])
        self.assertIsNone(response.json["confidence"])

    def test_forecast_api_does_not_predict_during_regime_warmup(self):
        candles, fixed_now = self.forecast_candles(count=45)
        with patch.object(dashboard, "load_candles", return_value=candles), \
             patch.object(dashboard, "load_model") as load_model, \
             patch("data.candle_time.time.time", return_value=fixed_now):
            response = dashboard.app.test_client().get(
                "/api/forecast?symbol=BTC%2FUSDT&timeframe=15m"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["status"], "insufficient_data")
        self.assertIsNone(response.json["forecast"])
        self.assertIsNone(response.json["confidence"])
        load_model.assert_not_called()

    def test_forecast_api_rejects_unsupported_timeframe(self):
        response = dashboard.app.test_client().get(
            "/api/forecast?symbol=BTC%2FUSDT&timeframe=1m"
        )
        self.assertEqual(response.status_code, 400)


    def test_research_static_route_alias(self):
        response = dashboard.app.test_client().get("/research.html")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"research.js", response.data)


if __name__ == "__main__":
    unittest.main()
