"""Market-moving news ingestion, provenance, sentiment and crypto impact research."""
from .news_engine import parse_rss,fetch_feed,ingest_sources
from .normalizer import normalize_headlines
from .sentiment import score_headline
from .event_impact import classify_event
from .news_filter import filter_news
from .sources import DEFAULT_SOURCES
from .pipeline import collect_market_news
__all__=["parse_rss","fetch_feed","ingest_sources","normalize_headlines","score_headline","classify_event","filter_news","DEFAULT_SOURCES","collect_market_news"]
