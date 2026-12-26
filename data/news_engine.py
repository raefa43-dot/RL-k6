"""Public, best-effort news aggregation for RL-K6.

Headline classification is deliberately heuristic: it flags topics and possible
sentiment; it does not claim causal price impact or replace market validation.
"""
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse
from urllib.request import Request, urlopen


NEWS_FEEDS = (
    ("Google News · Crypto Arabic", "https://news.google.com/rss/search?q=crypto+OR+bitcoin+OR+%D8%A7%D9%84%D8%B9%D9%85%D9%84%D8%A7%D8%AA+%D8%A7%D9%84%D8%B1%D9%82%D9%85%D9%8A%D8%A9&hl=ar&gl=US&ceid=US:ar", "crypto"),
    ("Google News · Whales", "https://news.google.com/rss/search?q=bitcoin+whale+OR+crypto+whale+OR+large+holder&hl=en-US&gl=US&ceid=US:en", "whales"),
    ("Google News · Funds and ETFs", "https://news.google.com/rss/search?q=crypto+fund+OR+bitcoin+ETF+OR+institutional+flows&hl=en-US&gl=US&ceid=US:en", "institutional"),
    ("Google News · Federal Reserve", "https://news.google.com/rss/search?q=Federal+Reserve+OR+Fed+rates+OR+inflation+markets&hl=en-US&gl=US&ceid=US:en", "macro"),
    ("Google News · Equities", "https://news.google.com/rss/search?q=technology+stocks+OR+consumer+stocks+OR+industrial+stocks+markets&hl=en-US&gl=US&ceid=US:en", "equities"),
    ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/", "crypto"),
    ("Cointelegraph", "https://cointelegraph.com/rss", "crypto"),
)

TOPIC_RULES = (
    ("whale_activity", ("whale", "large holder", "wallet transfer", "الحيتان", "حوت", "محفظة ضخمة", "تحويلات ضخمة")),
    ("institutional_flows", ("institutional", "etf", "fund inflow", "fund outflow", "asset manager", "صندوق", "تدفقات", "مؤسسات")),
    ("central_bank_macro", ("federal reserve", "fed", "interest rate", "inflation", "fomc", "الاحتياطي الفيدرالي", "الفيدرالي", "الفائدة", "التضخم")),
    ("equities_cross_market", ("stock", "equities", "nasdaq", "s&p 500", "technology shares", "consumer stocks", "industrial stocks", "أسهم", "الأسهم", "ناسداك")),
    ("regulation", ("regulation", "sec ", "lawsuit", "ban ", "approval", "قانون", "تنظيم", "حظر", "موافقة")),
    ("security_network", ("hack", "exploit", "breach", "outage", "attack", "اختراق", "قرصنة", "تعطل")),
)

POSITIVE_TERMS = ("surge", "rally", "gain", "growth", "approval", "inflow", "record high", "ارتفاع", "صعود", "مكاسب", "نمو", "موافقة", "تدفقات داخلة")
NEGATIVE_TERMS = ("crash", "fall", "drop", "loss", "outflow", "liquidation", "hack", "ban", "lawsuit", "هبوط", "انخفاض", "خسائر", "تصفية", "اختراق", "حظر")

ASSET_ALIASES = {
    "BTC": ("bitcoin", "btc", "بيتكوين"),
    "ETH": ("ethereum", "ether", "eth", "إيثيريوم"),
    "BNB": ("bnb", "binance coin"),
    "SOL": ("solana", "sol"),
    "XRP": ("xrp", "ripple"),
    "ZEC": ("zec", "zcash"),
    "LINK": ("chainlink", "link"),
    "LTC": ("litecoin", "ltc"),
}


def _text(element, names):
    for child in list(element):
        tag = child.tag.rsplit("}", 1)[-1].lower()
        if tag in names and child.text:
            return child.text.strip()
    return ""


def _feed_items(root):
    for element in root.iter():
        if element.tag.rsplit("}", 1)[-1].lower() in {"item", "entry"}:
            yield element


def _link(element):
    direct = _text(element, {"link"})
    if direct:
        return direct
    for child in list(element):
        if child.tag.rsplit("}", 1)[-1].lower() == "link":
            href = child.attrib.get("href", "").strip()
            if href:
                return href
    return ""


def _published(element):
    raw = _text(element, {"pubdate", "published", "updated", "date"})
    if not raw:
        return None, 0
    try:
        try:
            parsed = parsedate_to_datetime(raw)
        except (TypeError, ValueError, OverflowError):
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        parsed = parsed.astimezone(timezone.utc)
        return parsed.isoformat(), parsed.timestamp()
    except (TypeError, ValueError, OverflowError):
        return None, 0


def _classify(title):
    text = title.casefold()
    topics = [name for name, terms in TOPIC_RULES if any(term in text for term in terms)]
    positive = sum(term in text for term in POSITIVE_TERMS)
    negative = sum(term in text for term in NEGATIVE_TERMS)
    sentiment = "positive" if positive > negative else "negative" if negative > positive else "neutral"
    assets = [
        symbol for symbol, aliases in ASSET_ALIASES.items()
        if any(re.search(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])", text) for alias in aliases)
    ]
    if not topics:
        topics = ["crypto_market"]
    impact_level = "high" if len(topics) >= 2 or any(
        topic in topics for topic in ("whale_activity", "central_bank_macro", "security_network")
    ) else "medium" if topics != ["crypto_market"] else "low"
    return {
        "topics": topics,
        "sentiment": sentiment,
        "impact_level": impact_level,
        "affected_assets": assets,
        "analysis_type": "keyword_heuristic",
        "impact_assessment": "potential_not_causal",
    }


def fetch_fear_greed(timeout=8):
    """Read Alternative.me's public Fear & Greed endpoint; return unavailable on failure."""
    url = "https://api.alternative.me/fng/?limit=1&format=json"
    try:
        request = Request(url, headers={"User-Agent": "RL-k6-NewsEngine/1.0"})
        with urlopen(request, timeout=timeout) as response:
            payload = __import__("json").loads(response.read().decode("utf-8"))
        row = (payload.get("data") or [])[0]
        value = int(row["value"])
        if not 0 <= value <= 100:
            raise ValueError("Fear & Greed value outside 0..100")
        return {
            "status": "ok",
            "value": value,
            "classification": str(row.get("value_classification") or ""),
            "timestamp": datetime.fromtimestamp(int(row["timestamp"]), tz=timezone.utc).isoformat(),
            "source": "Alternative.me",
            "url": url,
        }
    except Exception as exc:
        return {"status": "unavailable", "message": f"{type(exc).__name__}: {exc}", "source": "Alternative.me"}


def fetch_market_news(limit=40, timeout=10):
    """Aggregate public RSS headlines and enrich them with transparent keyword tags."""
    collected = []
    failed_sources = []
    successful_sources = []

    for source, feed_url, feed_group in NEWS_FEEDS:
        try:
            request = Request(feed_url, headers={"User-Agent": "RL-k6-NewsEngine/1.0"})
            with urlopen(request, timeout=timeout) as response:
                root = ET.fromstring(response.read())
            source_count = 0
            for element in _feed_items(root):
                title = " ".join(_text(element, {"title"}).split())
                link = _link(element)
                parsed = urlparse(link)
                if not title or parsed.scheme not in {"https"} or not parsed.netloc:
                    continue
                published, epoch = _published(element)
                enriched = {
                    "source": source,
                    "source_group": feed_group,
                    "title": title,
                    "url": link,
                    "published_at": published,
                }
                enriched.update(_classify(title))
                enriched["_sort"] = epoch
                collected.append(enriched)
                source_count += 1
            if source_count:
                successful_sources.append(source)
            else:
                failed_sources.append({"source": source, "error": "No valid headlines returned"})
        except Exception as exc:
            failed_sources.append({"source": source, "error": f"{type(exc).__name__}: {exc}"})

    unique = {}
    for item in collected:
        unique.setdefault(item["url"], item)
    ordered = sorted(unique.values(), key=lambda item: item["_sort"], reverse=True)[:max(1, int(limit))]
    for item in ordered:
        item.pop("_sort", None)

    status = "ok" if successful_sources and not failed_sources else "partial" if successful_sources else "unavailable"
    return {
        "status": status,
        "items": ordered,
        "sources": successful_sources,
        "source_count": len(successful_sources),
        "failed_sources": failed_sources,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "analysis_disclaimer": "Keyword-based topic and sentiment tags are informational, not verified causal price-impact analysis.",
        "fear_greed": fetch_fear_greed(timeout=min(timeout, 8)),
    }
