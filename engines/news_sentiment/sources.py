"""Curated source profiles. Empty feed lists require explicit configured endpoints."""
DEFAULT_SOURCES={
 "federal_reserve":{"category":"central_bank","reliability":1.0,"feeds":["https://www.federalreserve.gov/feeds/press_all.xml"]},
 "sec":{"category":"regulation","reliability":.98,"feeds":["https://www.sec.gov/news/pressreleases.rss"]},
 "cftc":{"category":"regulation","reliability":.98,"feeds":[]},
 "institutional_funds":{"category":"institutional_flows","reliability":.85,"feeds":[]},
 "on_chain_whales":{"category":"whale_activity","reliability":.75,"feeds":[]},
 "consumer_equities":{"category":"consumer_equities","reliability":.85,"feeds":[]},
 "industrial_equities":{"category":"industrial_equities","reliability":.85,"feeds":[]},
 "macro_economics":{"category":"macro","reliability":.9,"feeds":[]},
 "crypto_markets":{"category":"crypto_market","reliability":.8,"feeds":[]}}
