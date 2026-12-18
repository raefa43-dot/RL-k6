"""Configured live RSS searches plus official feeds; provider provenance remains explicit."""
DEFAULT_SOURCES={
 "federal_reserve":{"category":"central_bank","reliability":1.0,"feeds":["https://www.federalreserve.gov/feeds/press_all.xml","https://news.google.com/rss/search?q=Federal+Reserve+FOMC+Powell+interest+rates&hl=en-US&gl=US&ceid=US:en"]},
 "sec":{"category":"regulation","reliability":.98,"feeds":["https://www.sec.gov/news/pressreleases.rss","https://news.google.com/rss/search?q=SEC+crypto+regulation+ETF+enforcement&hl=en-US&gl=US&ceid=US:en"]},
 "institutional_funds":{"category":"institutional_flows","reliability":.65,"feeds":["https://news.google.com/rss/search?q=Bitcoin+Ethereum+ETF+fund+flows+institutional+investors&hl=en-US&gl=US&ceid=US:en"]},
 "on_chain_whales":{"category":"whale_activity","reliability":.65,"feeds":["https://news.google.com/rss/search?q=crypto+whale+large+wallet+on-chain+transfer&hl=en-US&gl=US&ceid=US:en"]},
 "consumer_equities":{"category":"consumer_equities","reliability":.65,"feeds":["https://news.google.com/rss/search?q=US+consumer+stocks+retail+sales+earnings+consumer+spending&hl=en-US&gl=US&ceid=US:en"]},
 "industrial_equities":{"category":"industrial_equities","reliability":.65,"feeds":["https://news.google.com/rss/search?q=US+industrial+stocks+manufacturing+industrial+production+earnings&hl=en-US&gl=US&ceid=US:en"]},
 "macro_economics":{"category":"macro","reliability":.65,"feeds":["https://news.google.com/rss/search?q=US+CPI+PCE+inflation+jobs+GDP+economic+data&hl=en-US&gl=US&ceid=US:en"]},
 "crypto_markets":{"category":"crypto_market","reliability":.65,"feeds":["https://news.google.com/rss/search?q=Bitcoin+Ethereum+crypto+market+digital+assets+news&hl=en-US&gl=US&ceid=US:en"]},
 "cftc":{"category":"regulation","reliability":.98,"feeds":[]}}
