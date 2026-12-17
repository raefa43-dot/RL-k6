import html
import math
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse
from urllib.request import Request, urlopen


NEWS_FEEDS = (
    (
        "Google News العربية",
        "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%B9%D9%85%D9%84%D8%A7%D8%AA+%D8%A7%D9%84%D8%B1%D9%82%D9%85%D9%8A%D8%A9+OR+%D8%A8%D9%8A%D8%AA%D9%83%D9%88%D9%8A%D9%86+when%3A2d&hl=ar&gl=EG&ceid=EG%3Aar",
    ),
    (
        "Google News English",
        "https://news.google.com/rss/search?q=cryptocurrency+OR+bitcoin+OR+ethereum+when%3A2d&hl=en-US&gl=US&ceid=US%3Aen",
    ),
    ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
    ("Cointelegraph", "https://cointelegraph.com/rss"),
    ("Decrypt", "https://decrypt.co/feed"),
    ("The Block", "https://www.theblock.co/rss.xml"),
    ("Bitcoin.com News", "https://news.bitcoin.com/feed/"),
    ("CryptoSlate", "https://cryptoslate.com/feed/"),
)

# Headline/summary lexicon. This is transparent rule-based sentiment, not an ML model.
_POSITIVE_TERMS = (
    "surge", "surges", "soars", "rally", "rallies", "jumps", "gains", "gain",
    "rises", "rise", "climbs", "breakout", "bullish", "record high",
    "all-time high", "approval", "approved", "adoption", "inflows",
    "fund inflows", " ETF approval", "partnership", "launches", "upgrade",
    "ارتفاع", "صعود", "مكاسب", "يرتفع", "ترتفع", "يقفز", "قفزة",
    "انتعاش", "اختراق صعودي", "موافقة", "اعتماد", "تدفقات داخلة",
    "تدفقات استثمارية", "قمة تاريخية", "شراكة", "ترقية",
)
_NEGATIVE_TERMS = (
    "plunge", "plunges", "crash", "crashes", "tumbles", "drops", "drop",
    "falls", "fall", "declines", "decline", "sell-off", "selloff",
    "bearish", "outflows", "liquidation", "liquidations", "hack", "hacked",
    "exploit", "exploited", "breach", "ban", "banned", "rejects", "rejected",
    "lawsuit", "investigation", "bankruptcy", "insolvency", "delisting",
    "downgrade", "security flaw", "هبوط", "تراجع", "خسائر", "ينخفض",
    "تنخفض", "ينهار", "انهيار", "هبوط حاد", "تصفية", "تصفية قسرية",
    "اختراق أمني", "سرقة", "قرصنة", "حظر", "منع", "رفض", "دعوى قضائية",
    "تحقيق", "إفلاس", "شطب", "تدفقات خارجة", "ثغرة أمنية",
)


def _clean_text(value):
    value = html.unescape(value or "")
    value = re.sub(r"<[^>]*>", " ", value)
    return " ".join(value.split())


def _local_name(tag):
    return tag.rsplit("}", 1)[-1].lower()


def _child_text(element, names):
    for child in element:
        if _local_name(child.tag) in names:
            value = "".join(child.itertext()).strip()
            if value:
                return value
    return ""


def _entry_link(entry):
    for child in entry:
        if _local_name(child.tag) != "link":
            continue
        href = (child.attrib.get("href") or "").strip()
        if href:
            return href
        if child.text and child.text.strip():
            return child.text.strip()
    return ""


def _parse_published(raw_date):
    if not raw_date:
        return None, 0.0
    try:
        parsed = parsedate_to_datetime(raw_date)
    except (TypeError, ValueError, OverflowError):
        try:
            parsed = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
        except (TypeError, ValueError, OverflowError):
            return None, 0.0
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    parsed = parsed.astimezone(timezone.utc)
    return parsed.isoformat(), parsed.timestamp()


def _term_matches(text, term):
    escaped = re.escape(term.lower())
    if term.isascii() and re.fullmatch(r"[a-z0-9 -]+", term.lower()):
        pattern = r"(?<![a-z0-9])" + escaped + r"(?![a-z0-9])"
        return re.search(pattern, text) is not None
    return term.lower() in text


def analyze_news_direction(title, summary=""):
    """Return transparent bullish/bearish/neutral headline sentiment metadata."""
    text = (str(title or "") + " " + str(summary or "")).lower()
    positive = [term for term in _POSITIVE_TERMS if _term_matches(text, term)]
    negative = [term for term in _NEGATIVE_TERMS if _term_matches(text, term)]
    raw_score = float(len(positive) - len(negative))
    if raw_score >= 1:
        direction = "bullish"
        direction_ar = "صعودي"
    elif raw_score <= -1:
        direction = "bearish"
        direction_ar = "هبوطي"
    else:
        direction = "neutral"
        direction_ar = "محايد"

    matches = len(positive) + len(negative)
    if matches >= 3 and abs(raw_score) >= 2:
        confidence = "high"
    elif matches >= 2 and abs(raw_score) >= 1:
        confidence = "medium"
    else:
        confidence = "low"

    return {
        "direction": direction,
        "direction_ar": direction_ar,
        "sentiment_score": round(math.tanh(raw_score / 2.0), 4),
        "sentiment_confidence": confidence,
        "positive_signals": positive,
        "negative_signals": negative,
        "sentiment_method": "keyword_lexicon_v1",
    }


def _fetch_feed(source, feed_url):
    request = Request(
        feed_url,
        headers={"User-Agent": "RL-k6-NewsEngine/2.0 (+https://github.com/raefa43-dot/RL-k6)"},
    )
    with urlopen(request, timeout=8) as response:
        root = ET.fromstring(response.read())

    entries = [
        node for node in root.iter()
        if _local_name(node.tag) in {"item", "entry"}
    ]
    items = []
    for entry in entries:
        title = _clean_text(_child_text(entry, {"title"}))
        link = _entry_link(entry)
        parsed_link = urlparse(link)
        if not title or parsed_link.scheme != "https" or not parsed_link.netloc:
            continue

        summary = _clean_text(_child_text(
            entry, {"description", "summary", "content", "encoded"}
        ))[:1200]
        raw_date = _child_text(
            entry, {"pubdate", "published", "updated", "date"}
        )
        published, published_epoch = _parse_published(raw_date)
        item_source = _clean_text(_child_text(entry, {"source"})) or source
        sentiment = analyze_news_direction(title, summary)
        items.append({
            "source": item_source,
            "feed_source": source,
            "title": title,
            "summary": summary,
            "url": link,
            "published_at": published,
            "_sort": published_epoch,
            **sentiment,
        })
    return items


def _market_direction(items):
    if not items:
        return {
            "direction": "neutral",
            "direction_ar": "محايد",
            "sentiment_score": 0.0,
            "counts": {"bullish": 0, "bearish": 0, "neutral": 0},
        }
    counts = {"bullish": 0, "bearish": 0, "neutral": 0}
    scores = []
    for item in items:
        direction = item.get("direction", "neutral")
        counts[direction if direction in counts else "neutral"] += 1
        scores.append(float(item.get("sentiment_score") or 0.0))
    average = sum(scores) / len(scores)
    if average >= 0.15:
        direction, direction_ar = "bullish", "صعودي"
    elif average <= -0.15:
        direction, direction_ar = "bearish", "هبوطي"
    else:
        direction, direction_ar = "neutral", "محايد"
    return {
        "direction": direction,
        "direction_ar": direction_ar,
        "sentiment_score": round(average, 4),
        "counts": counts,
    }


def fetch_market_news(limit=40):
    """Fetch independent public RSS/Atom feeds and classify headline direction."""
    collected = []
    source_stats = []
    failed_sources = []

    with ThreadPoolExecutor(max_workers=min(8, len(NEWS_FEEDS))) as executor:
        futures = {
            executor.submit(_fetch_feed, source, feed_url): source
            for source, feed_url in NEWS_FEEDS
        }
        for future in as_completed(futures):
            source = futures[future]
            try:
                items = future.result()
                collected.extend(items)
                source_stats.append({
                    "source": source,
                    "status": "ok",
                    "items": len(items),
                })
            except Exception as exc:
                failure = {
                    "source": source,
                    "error": f"{type(exc).__name__}: {exc}",
                }
                failed_sources.append(failure)
                source_stats.append({
                    "source": source,
                    "status": "error",
                    "items": 0,
                    "error": failure["error"],
                })

    unique = {}
    for item in collected:
        unique.setdefault(item["url"], item)

    ordered = sorted(
        unique.values(),
        key=lambda item: item["_sort"],
        reverse=True,
    )[:max(1, int(limit))]
    for item in ordered:
        item.pop("_sort", None)

    if not failed_sources:
        status = "ok"
    elif ordered:
        status = "partial"
    else:
        status = "unavailable"

    return {
        "status": status,
        "items": ordered,
        "sources": [source for source, _ in NEWS_FEEDS],
        "source_stats": sorted(source_stats, key=lambda item: item["source"]),
        "failed_sources": failed_sources,
        "market_direction": _market_direction(ordered),
        "analysis_note": "Headline and RSS summary sentiment only; not a price forecast.",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }
