"""End-to-end market news collection pipeline for the RL-K6 research engine."""
from datetime import datetime,timezone
from .news_engine import ingest_sources
from .normalizer import normalize_headlines
from .news_filter import filter_news
from .sources import DEFAULT_SOURCES

def collect_market_news(sources=None,max_feeds=30,max_age_hours=72,min_reliability=.35,now=None):
    """Fetch configured feeds, normalize/deduplicate, score and prioritize headlines.

    Network access occurs only when this function is called. No orders or trading actions
    are produced. Partial source failures are returned in errors, not silently discarded.
    """
    configured=DEFAULT_SOURCES if sources is None else sources
    fetched=ingest_sources(configured,max_feeds=max_feeds)
    normalized=normalize_headlines(fetched["items"])
    analyzed=filter_news(normalized,max_age_hours=max_age_hours,
                         min_reliability=min_reliability,now=now)
    counts={}
    for item in analyzed:
        key=item.get("category") or "uncategorized"
        counts[key]=counts.get(key,0)+1
    return {"status":"ok" if analyzed and not fetched["errors"] else
            "partial" if analyzed or fetched["errors"] else "empty",
            "fetched_at":(now or datetime.now(timezone.utc)).isoformat(),
            "items":analyzed,"source_errors":fetched["errors"],
            "category_counts":counts,"total_items":len(analyzed),
            "automated_trade_action":False}
