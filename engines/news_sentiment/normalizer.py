"""Normalize untrusted headline records without fetching network content."""
from urllib.parse import urlparse
def normalize_headlines(items):
    if not isinstance(items,(list,tuple)): raise TypeError("items must be a sequence")
    output=[]; seen=set()
    for item in items:
        if not isinstance(item,dict): continue
        title=" ".join(str(item.get("title","")).split()); url=str(item.get("url","")).strip(); parsed=urlparse(url)
        if not title or parsed.scheme!="https" or not parsed.netloc or url in seen: continue
        seen.add(url); output.append({"title":title,"url":url,"source":str(item.get("source","unknown"))[:120],"published_at":item.get("published_at")})
    return output
