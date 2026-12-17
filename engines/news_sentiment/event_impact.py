"""Conservative event-risk tags based on explicit keyword groups."""
EVENTS={"security_incident":{"hack","exploit","breach","اختراق"},"regulatory":{"ban","lawsuit","regulation","حظر","دعوى"},"market_stress":{"liquidation","insolvency","crash","تصفية","إفلاس"}}
def classify_event(title):
    if not isinstance(title,str): raise TypeError("title must be a string")
    text=title.lower(); found=[name for name,terms in EVENTS.items() if any(term in text for term in terms)]
    return {"event_types":found,"risk_flag":bool(found),"requires_review":bool(found),"automated_trade_action":False}
