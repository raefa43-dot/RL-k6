"""Normalize and deduplicate untrusted market headlines."""
from datetime import datetime,timezone
from urllib.parse import urlparse
def normalize_headlines(items):
 if not isinstance(items,(list,tuple)):raise TypeError("items must be a sequence")
 out=[];seen=set()
 for item in items:
  if not isinstance(item,dict):continue
  title=" ".join(str(item.get("title","")).split())[:4000];url=str(item.get("url","")).strip();p=urlparse(url)
  if not title or p.scheme!="https" or not p.hostname or p.username or p.password:continue
  key=url.split("#",1)[0].rstrip("/").casefold()
  if key in seen:continue
  seen.add(key);published=item.get("published_at")
  if published:
   try:
    dt=datetime.fromisoformat(str(published).replace("Z","+00:00"))
    if dt.tzinfo is None:dt=dt.replace(tzinfo=timezone.utc)
    published=dt.astimezone(timezone.utc).isoformat()
   except (TypeError,ValueError):published=None
  reliability=item.get("source_reliability")
  if isinstance(reliability,bool) or not isinstance(reliability,(int,float)) or not 0<=reliability<=1:reliability=None
  out.append({**item,"title":title,"url":url,"source":str(item.get("source","unknown"))[:120],"published_at":published,"source_reliability":reliability})
 return out
