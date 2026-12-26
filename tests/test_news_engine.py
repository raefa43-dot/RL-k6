import json

from data import news_engine


def test_classify_detects_whales_and_negative_sentiment():
    result = news_engine._classify("Bitcoin whale transfers billions to exchange amid market crash")

    assert "whale_activity" in result["topics"]
    assert result["sentiment"] == "negative"
    assert result["impact_level"] == "high"
    assert "BTC" in result["affected_assets"]
    assert result["analysis_type"] == "keyword_heuristic"
    assert result["impact_assessment"] == "potential_not_causal"


def test_classify_detects_fed_and_equities_topics():
    result = news_engine._classify("Federal Reserve rate decision hits technology stocks")

    assert "central_bank_macro" in result["topics"]
    assert "equities_cross_market" in result["topics"]
    assert result["impact_level"] == "high"


def test_fetch_market_news_handles_rss_and_fear_greed(monkeypatch):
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
        url = request.full_url
        if "alternative.me" in url:
            return Response(json.dumps(fear_greed).encode("utf-8"))
        return Response(rss)

    monkeypatch.setattr(news_engine, "urlopen", fake_urlopen)
    result = news_engine.fetch_market_news(limit=5)

    assert result["status"] == "ok"
    assert result["source_count"] == len(news_engine.NEWS_FEEDS)
    assert result["items"]
    item = result["items"][0]
    assert item["url"] == "https://example.com/story"
    assert "institutional_flows" in item["topics"]
    assert item["sentiment"] == "positive"
    assert result["fear_greed"]["status"] == "ok"
    assert result["fear_greed"]["value"] == 62


def test_fetch_market_news_survives_all_source_failures(monkeypatch):
    def fail_urlopen(request, timeout=0):
        raise TimeoutError("offline")

    monkeypatch.setattr(news_engine, "urlopen", fail_urlopen)
    result = news_engine.fetch_market_news(limit=5)

    assert result["status"] == "unavailable"
    assert result["items"] == []
    assert len(result["failed_sources"]) == len(news_engine.NEWS_FEEDS)
    assert result["fear_greed"]["status"] == "unavailable"
