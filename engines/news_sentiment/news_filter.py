"""Conservative headline gating for research; flagged events require human review."""
from .sentiment import score_headline
from .event_impact import classify_event
def filter_news(items,block_on_risk=True):
 if not isinstance(items,(list,tuple)): raise TypeError("items must be a sequence")
 output=[]
 for item in items:
  if not isinstance(item,dict) or not isinstance(item.get("title"),str): continue
  sentiment=score_headline(item["title"]); event=classify_event(item["title"])
  allowed=not (block_on_risk and event["risk_flag"])
  output.append({**item,"sentiment":sentiment,"event":event,"research_filter":"allow" if allowed else "hold_for_review","automated_trade_action":False})
 return output
