import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
from engines.news_sentiment.news_engine import parse_rss, ingest_sources
from engines.news_sentiment.normalizer import normalize_headlines
from engines.news_sentiment.sentiment import score_headline
from engines.news_sentiment.event_impact import classify_event
from engines.news_sentiment.news_filter import filter_news
from engines.news_sentiment.sources import DEFAULT_SOURCES

class NewsEngineLiveResearchTests(unittest.TestCase):
    def test_rss_metadata_publisher_and_stable_id(self):
        xml='<rss><channel><item><title>Fed signals rate cut</title><link>https://publisher.test/a</link><pubDate>Thu, 18 Dec 2026 10:00:00 GMT</pubDate><source>Publisher One</source></item></channel></rss>'
        rows=parse_rss(xml,"macro","central_bank",.9)
        self.assertEqual(rows[0]["publisher"],"Publisher One")
        self.assertEqual(rows[0]["category"],"central_bank")
        self.assertTrue(rows[0]["id"])
        self.assertTrue(rows[0]["published_at"].endswith("+00:00"))

    def test_rejects_dtd_oversize_invalid_and_non_http_links(self):
        with self.assertRaisesRegex(ValueError,"DTD"):
            parse_rss('<!DOCTYPE rss [<!ENTITY x "bad">]><rss/>')
        with self.assertRaises(ValueError):
            parse_rss("x" * 2_000_001)
        rows=parse_rss('<rss><channel><item><title>x</title><link>javascript:alert(1)</link></item></channel></rss>')
        self.assertEqual(rows,[])

    def test_atom_feed_and_deduplication(self):
        atom='<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Whale wallet transfer</title><link href="https://example.test/a"/><updated>2026-12-18T10:00:00Z</updated></entry></feed>'
        self.assertEqual(len(parse_rss(atom)),1)
        rows=normalize_headlines([{"title":"A","url":"https://example.test/a"},{"title":"A duplicate","url":"https://example.test/a#fragment"},{"title":"bad","url":"http://example.test"}])
        self.assertEqual(len(rows),1)

    def test_sentiment_negation_and_intensifier(self):
        self.assertEqual(score_headline("Bitcoin bullish growth")["label"],"positive")
        self.assertEqual(score_headline("Bitcoin not bullish")["label"],"negative")
        self.assertEqual(score_headline("Bitcoin sharply crashes")["label"],"negative")
        self.assertEqual(score_headline("routine market update")["label"],"neutral")

    def test_event_channels_cover_requested_market_drivers(self):
        cases={
            "Large whale wallet transfer": "whale_activity",
            "Bitcoin ETF institutional inflow": "institutional_flows",
            "Federal Reserve raises interest rates": "central_bank",
            "US retail sales consumer spending": "consumer_equities",
            "US industrial production manufacturing": "industrial_equities",
            "CPI inflation data": "macro_data",
        }
        for title,kind in cases.items():
            self.assertIn(kind,classify_event(title)["event_types"])
        self.assertFalse(classify_event("ordinary market session")["risk_flag"])

    def test_filter_uses_age_reliability_and_review_reasons(self):
        now=datetime(2026,12,18,tzinfo=timezone.utc)
        recent=(now-timedelta(hours=1)).isoformat()
        item={"title":"Federal Reserve rate hike","url":"https://example.test/a","published_at":recent,"source_reliability":.9}
        result=filter_news([item],now=now)[0]
        self.assertEqual(result["research_filter"],"hold_for_review")
        stale={**item,"title":"Routine market update","published_at":(now-timedelta(days=5)).isoformat()}
        self.assertIn("stale_news",filter_news([stale],now=now)[0]["filter_reasons"])
        weak={**item,"title":"Routine market update","source_reliability":.1}
        self.assertEqual(filter_news([weak],now=now)[0]["research_filter"],"hold_for_review")

    def test_default_source_catalog_has_each_requested_category(self):
        categories={v["category"] for v in DEFAULT_SOURCES.values()}
        self.assertTrue({"whale_activity","institutional_flows","central_bank","consumer_equities","industrial_equities","macro"} <= categories)
        self.assertTrue(DEFAULT_SOURCES["on_chain_whales"]["feeds"])

if __name__=="__main__":
    unittest.main()

class NewsPipelineTests(unittest.TestCase):
    def test_pipeline_composes_fetch_normalize_and_filter(self):
        from engines.news_sentiment.pipeline import collect_market_news
        sample={"items":[{"title":"Bitcoin bullish growth","url":"https://source.test/a",
                          "source":"fixture","category":"crypto_market","source_reliability":.9,
                          "published_at":"2026-12-18T11:00:00+00:00"}],"errors":[]}
        with patch("engines.news_sentiment.pipeline.ingest_sources",return_value=sample):
            result=collect_market_news({"fixture":{"feeds":[]}},now=datetime(2026,12,18,12,tzinfo=timezone.utc))
        self.assertEqual(result["status"],"ok")
        self.assertEqual(result["total_items"],1)
        self.assertEqual(result["category_counts"]["crypto_market"],1)
        self.assertFalse(result["automated_trade_action"])

