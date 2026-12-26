import json
import unittest
from unittest.mock import patch

from data import news_engine


class NewsEngineTests(unittest.TestCase):
    def test_classify_detects_whales_and_negative_sentiment(self):
        result = news_engine._classify(
            "Bitcoin whale transfers billions to exchange amid market crash"
        )

        self.assertIn("whale_activity", result["topics"])
        self.assertEqual(result["sentiment"], "negative")
        self.assertEqual(result["impact_level"], "high")
        self.assertIn("BTC", result["affected_assets"])
        self.assertEqual(result["analysis_type"], "keyword_heuristic")
        self.assertEqual(result["impact_assessment"], "potential_not_causal")

    def test_classify_detects_fed_and_equities_topics(self):
        result = news_engine._classify(
            "Federal Reserve rate decision hits technology stocks"
        )

        self.assertIn("central_bank_macro", result["topics"])
        self.assertIn("equities_cross_market", result["topics"])
        self.assertEqual(result["impact_level"], "high")

    def test_fetch_market_news_handles_rss_and_fear_greed(self):
        rss = b"""<?xml version="1.0"?>
        <rss><channel><item>
          <title>Bitcoin ETF fund inflow brings gains</title>
          <link>https://example.com/story</link>
          <pubDate>Fri, 26 Dec 2026 03:00:00 GMT</pubDate>
        </item></channel></rss>"""
        fear_greed = {
            "data": [{
                "value": "62",
                "value_classification": "Greed",
                "timestamp": "1798254000",
            }]
        }

        class Response:
            def __init__(self, payload):
                self.payload = payload

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return self.payload

        def fake_urlopen(request, timeout=0):
            if "alternative.me" in request.full_url:
                return Response(json.dumps(fear_greed).encode("utf-8"))
            return Response(rss)

        with patch.object(news_engine, "urlopen", side_effect=fake_urlopen):
            result = news_engine.fetch_market_news(limit=5)

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["source_count"], len(news_engine.NEWS_FEEDS))
        self.assertTrue(result["items"])
        item = result["items"][0]
        self.assertEqual(item["url"], "https://example.com/story")
        self.assertIn("institutional_flows", item["topics"])
        self.assertEqual(item["sentiment"], "positive")
        self.assertEqual(result["fear_greed"]["status"], "ok")
        self.assertEqual(result["fear_greed"]["value"], 62)

    def test_fetch_market_news_survives_all_source_failures(self):
        with patch.object(news_engine, "urlopen", side_effect=TimeoutError("offline")):
            result = news_engine.fetch_market_news(limit=5)

        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["items"], [])
        self.assertEqual(len(result["failed_sources"]), len(news_engine.NEWS_FEEDS))
        self.assertEqual(result["fear_greed"]["status"], "unavailable")


if __name__ == "__main__":
    unittest.main()
