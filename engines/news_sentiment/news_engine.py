"""Parse RSS XML into normalized headline records; network access is injected externally."""
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
def parse_rss(payload,source="unknown"):
 if isinstance(payload,bytes): payload=payload.decode("utf-8",errors="replace")
 if not isinstance(payload,str) or not payload.strip(): raise ValueError("RSS payload must be non-empty text")
 root=ET.fromstring(payload); results=[]
 for item in root.findall(".//item"):
  title=" ".join((item.findtext("title") or "").split()); url=(item.findtext("link") or "").strip()
  if not title or not url: continue
  raw=item.findtext("pubDate"); published=None
  if raw:
   try: published=parsedate_to_datetime(raw).isoformat()
   except (TypeError,ValueError,OverflowError): pass
  results.append({"title":title,"url":url,"source":source,"published_at":published})
 return results
