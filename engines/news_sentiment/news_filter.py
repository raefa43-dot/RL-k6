"""Research prioritization by provenance, freshness and event severity."""
from datetime import datetime,timezone
from .sentiment import score_headline
from .event_impact import classify_event
def filter_news(items,block_on_risk=True,max_age_hours=72,min_reliability=.35,now=None):
 if not isinstance(items,(list,tuple)):raise TypeError("items must be a sequence")
 if isinstance(max_age_hours,bool) or not isinstance(max_age_hours,(int,float)) or max_age_hours<0:raise ValueError("max_age_hours must be non-negative")
 current=now or datetime.now(timezone.utc)
 if current.tzinfo is None:current=current.replace(tzinfo=timezone.utc)
 out=[]
 for item in items:
  if not isinstance(item,dict) or not isinstance(item.get("title"),str):continue
  sentiment=score_headline(item["title"]);event=classify_event(item["title"]);reasons=[];age=None
  published=item.get("published_at")
  if published:
   try:
    dt=datetime.fromisoformat(str(published).replace("Z","+00:00"))
    if dt.tzinfo is None:dt=dt.replace(tzinfo=timezone.utc)
    age=max(0,(current-dt.astimezone(timezone.utc)).total_seconds()/3600)
   except (TypeError,ValueError):reasons.append("invalid_publication_date")
  else:reasons.append("publication_date_missing")
  reliability=item.get("source_reliability")
  if reliability is None:reasons.append("source_reliability_unverified")
  elif isinstance(reliability,bool) or not isinstance(reliability,(int,float)) or not 0<=reliability<=1:reasons.append("invalid_source_reliability")
  elif reliability<min_reliability:reasons.append("low_source_reliability")
  if age is not None and age>max_age_hours:reasons.append("stale_news")
  if event["risk_flag"] and block_on_risk:reasons.append("high_impact_event_requires_review")
  hold=bool("stale_news" in reasons or "low_source_reliability" in reasons or "invalid_source_reliability" in reasons or (event["risk_flag"] and block_on_risk))
  out.append({**item,"sentiment":sentiment,"event":event,"age_hours":round(age,2) if age is not None else None,"filter_reasons":reasons,"research_filter":"hold_for_review" if hold else "allow_with_caveats" if reasons else "allow","automated_trade_action":False})
 return out
