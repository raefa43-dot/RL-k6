import unittest
from unittest.mock import patch

from engines.news_engine import (
    NEWS_FEEDS,
    _market_direction,
    _parse_published,
    _term_matches,
    analyze_news_direction,
    fetch_market_news,
)


class NewsEngineTests(unittest.TestCase):

    def test_arabic_positive_headline_is_bullish(self):
        result = analyze_news_direction("ارتفاع بيتكوين مع تدفقات استثمارية قوية")
        self.assertEqual(result["direction"], "bullish")
        self.assertEqual(result["direction_ar"], "صعودي")
        self.assertGreater(result["sentiment_score"], 0)

    def test_english_negative_headline_is_bearish(self):
        result = analyze_news_direction("Bitcoin plunges after major exchange hack")
        self.assertEqual(result["direction"], "bearish")
        self.assertLess(result["sentiment_score"], 0)

    def test_mixed_signals_are_neutral(self):
        result = analyze_news_direction("Bitcoin rises as exchange faces lawsuit")
        self.assertEqual(result["direction"], "neutral")

    def test_plain_headline_is_neutral(self):
        result = analyze_news_direction("Bitcoin network activity report released")
        self.assertEqual(result["direction"], "neutral")

    def test_english_terms_match_whole_words(self):
        self.assertFalse(_term_matches("setup for the market", "up"))
        self.assertTrue(_term_matches("bitcoin price surges", "surges"))

    def test_date_parser_accepts_rfc_and_iso(self):
        published, epoch = _parse_published("2026-12-16T12:00:00Z")
        self.assertTrue(published.startswith("2026-12-16T12:00:00"))
        self.assertGreater(epoch, 0)

    def test_market_direction_aggregates_headlines(self):
        items = [
            {"direction": "bullish", "sentiment_score": 0.8},
            {"direction": "bullish", "sentiment_score": 0.7},
            {"direction": "bearish", "sentiment_score": -0.2},
        ]
        result = _market_direction(items)
        self.assertEqual(result["direction"], "bullish")
        self.assertEqual(result["counts"]["bullish"], 2)

    def test_feed_failures_are_reported_without_raising(self):
        with patch("engines.news_engine._fetch_feed", side_effect=RuntimeError("offline")):
            result = fetch_market_news(limit=5)
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(len(result["failed_sources"]), len(NEWS_FEEDS))
        self.assertEqual(result["market_direction"]["direction"], "neutral")

    def test_source_registry_is_expanded(self):
        self.assertGreaterEqual(len(NEWS_FEEDS), 8)


if __name__ == "__main__":
    unittest.main()
