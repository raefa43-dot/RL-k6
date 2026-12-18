"""Explainable event classification and crypto-market transmission channels."""
EVENTS={
"whale_activity":{"terms":("whale","large wallet","wallet transfer","dormant wallet","حوت","محفظة كبيرة","تحويلات ضخمة"),"risk":"medium","channels":("liquidity","supply_overhang")},
"institutional_flows":{"terms":("etf inflow","etf outflow","institutional buying","institutional selling","fund flows","صناديق","تدفقات المؤسسات"),"risk":"high","channels":("institutional_demand","liquidity")},
"central_bank":{"terms":("federal reserve","fomc","interest rate","rate cut","rate hike","powell","الاحتياطي الفدرالي","الفدرالي","الفائدة"),"risk":"high","channels":("usd_liquidity","risk_appetite")},
"consumer_equities":{"terms":("consumer spending","retail sales","consumer stocks","consumer confidence","إنفاق المستهلك","أسهم استهلاكية"),"risk":"medium","channels":("growth_expectations","risk_appetite")},
"industrial_equities":{"terms":("industrial stocks","manufacturing","industrial production","supply chain","أسهم صناعية","الإنتاج الصناعي"),"risk":"medium","channels":("growth_expectations","risk_appetite")},
"macro_data":{"terms":("cpi","inflation","ppi","payrolls","unemployment","gdp","pce","التضخم","البطالة"),"risk":"high","channels":("rates_expectations","usd_liquidity")},
"regulatory":{"terms":("sec lawsuit","regulatory approval","crypto regulation","ban","sanctions","تنظيم","حظر","عقوبات"),"risk":"high","channels":("market_access","legal_risk")},
"security_incident":{"terms":("hack","exploit","breach","ransomware","اختراق","ثغرة"),"risk":"critical","channels":("counterparty_risk","liquidity")},
"market_stress":{"terms":("liquidation","insolvency","bankruptcy","default","crash","تصفية","إفلاس"),"risk":"critical","channels":("forced_selling","counterparty_risk")}}
def _institutional_terms(text):
    words=set(text.replace("-"," ").split())
    matched=[]
    if "etf" in words and words.intersection({"inflow","inflows","outflow","outflows","flow","flows"}):
        matched.append("etf fund flow")
    if words.intersection({"institutional","institutions","institution"}):
        if words.intersection({"buying","buy","bought","selling","sell","sold","flows","flow","inflow","outflow"}):
            matched.append("institutional activity")
    if "fund" in words and words.intersection({"flow","flows","inflow","inflows","outflow","outflows"}):
        matched.append("fund flows")
    return matched
def classify_event(title):
    if not isinstance(title,str):raise TypeError("title must be a string")
    text=" ".join(title.casefold().split());matches=[]
    for name,spec in EVENTS.items():
        terms=[term for term in spec["terms"] if term in text]
        if name=="institutional_flows":terms.extend(_institutional_terms(text))
        if name=="whale_activity":
            words=set(text.replace("-"," ").split())
            if "whale" in words and words.intersection({"transfer","transfers","moving","moves","deposit","deposits","withdrawal","withdrawals"}):
                terms.append("whale transaction")
        if terms:matches.append({"type":name,"matched_terms":sorted(set(terms)),"risk_level":spec["risk"],"transmission_channels":list(spec["channels"])})
    rank={"none":0,"medium":2,"high":3,"critical":4}
    risk=max((m["risk_level"] for m in matches),key=lambda x:rank[x],default="none")
    return {"event_types":[m["type"] for m in matches],"events":matches,"risk_level":risk,
            "risk_flag":risk in ("high","critical"),"requires_review":risk in ("high","critical"),
            "confidence":min(1,.45+.15*len(matches)) if matches else 0.0,
            "automated_trade_action":False}
