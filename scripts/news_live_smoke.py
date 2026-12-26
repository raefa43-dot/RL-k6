"""Best-effort live connectivity check for public news and Fear & Greed sources.

This is intentionally separate from deterministic unit tests because it uses the
public internet and may report partial source availability.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.news_engine import fetch_market_news


def main():
    result = fetch_market_news(limit=5, timeout=6)
    fear_greed = result.get("fear_greed") or {}
    summary = {
        "news_status": result.get("status"),
        "rss_sources_ok": result.get("source_count", 0),
        "rss_sources_total": 7,
        "headlines_returned": len(result.get("items") or []),
        "fear_greed_status": fear_greed.get("status"),
        "fear_greed_value": fear_greed.get("value"),
        "fear_greed_label": fear_greed.get("classification"),
        "failed_sources": result.get("failed_sources") or [],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if not summary["rss_sources_ok"]:
        print("LIVE SMOKE FAILED: no RSS source returned a valid headline.")
        return 1
    if summary["fear_greed_status"] != "ok":
        print("LIVE SMOKE FAILED: Fear & Greed endpoint did not return a valid reading.")
        return 1
    print("LIVE SMOKE PASSED: at least one RSS feed and Fear & Greed endpoint responded.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
