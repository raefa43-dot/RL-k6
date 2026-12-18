"""Bounded RSS/Atom ingestion and optional HTTPS fetching for market research."""
import hashlib,re,urllib.request,urllib.error
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import timezone
from urllib.parse import urlparse
MAX_FEED_BYTES=2_000_000
MAX_ITEMS=500
MAX_TEXT=4000
def _valid_url(url):
 p=urlparse(str(url).strip())
 return p.scheme in ("http","https") and bool(p.hostname) and not p.username and not p.password
def _safe_payload(payload):
 if isinstance(payload,bytes):
  if len(payload)>MAX_FEED_BYTES:raise ValueError("feed exceeds size limit")
  payload=payload.decode("utf-8",errors="strict")
 if not isinstance(payload,str) or not payload.strip():raise ValueError("feed must be non-empty text")
 if len(payload.encode("utf-8"))>MAX_FEED_BYTES:raise ValueError("feed exceeds size limit")
 if re.search(r"<!\s*(DOCTYPE|ENTITY)",payload,re.I):raise ValueError("DTD/entities are forbidden")
 return payload
def _date(raw):
 if not raw:return None
 try:
  dt=parsedate_to_datetime(raw)
  if dt.tzinfo is None:dt=dt.replace(tzinfo=timezone.utc)
  return dt.astimezone(timezone.utc).isoformat()
 except (TypeError,ValueError,OverflowError):return None
def parse_rss(payload,source="unknown",category=None,reliability=None):
 payload=_safe_payload(payload)
 try:root=ET.fromstring(payload)
 except ET.ParseError as exc:raise ValueError("invalid RSS/Atom XML") from exc
 items=root.findall(".//item")+root.findall(".//{http://www.w3.org/2005/Atom}entry");rows=[]
 for item in items[:MAX_ITEMS]:
  title=" ".join((item.findtext("title") or item.findtext("{http://www.w3.org/2005/Atom}title") or "").split())[:MAX_TEXT]
  link=(item.findtext("link") or "").strip()
  if not link:
   node=item.find("{http://www.w3.org/2005/Atom}link")
   if node is not None:link=(node.attrib.get("href") or "").strip()
  if not title or not _valid_url(link):continue
  raw=item.findtext("pubDate") or item.findtext("published") or item.findtext("{http://www.w3.org/2005/Atom}published") or item.findtext("{http://www.w3.org/2005/Atom}updated")
  summary=" ".join((item.findtext("description") or item.findtext("{http://www.w3.org/2005/Atom}summary") or "").split())[:MAX_TEXT]
  publisher_node=item.find("source");publisher=(publisher_node.text or "").strip()[:160] if publisher_node is not None and publisher_node.text else str(source)[:120]
  uid=hashlib.sha256((link.lower().rstrip("/")+"|"+title.casefold()).encode()).hexdigest()
  rows.append({"id":uid,"title":title,"summary":summary,"url":link,"source":str(source)[:120],"publisher":publisher,"category":category,"source_reliability":reliability,"published_at":_date(raw)})
 return rows
class _RedirectGuard(urllib.request.HTTPRedirectHandler):
 def __init__(self,hosts):self.hosts=set(hosts)
 def redirect_request(self,req,fp,code,msg,headers,newurl):
  p=urlparse(newurl)
  if p.scheme!="https" or p.hostname not in self.hosts:raise ValueError("redirect target is not allowlisted HTTPS")
  return super().redirect_request(req,fp,code,msg,headers,newurl)
def fetch_feed(url,source="unknown",category=None,reliability=None,timeout=8.0,max_bytes=MAX_FEED_BYTES,allowed_hosts=None):
 if not _valid_url(url):raise ValueError("feed URL must use HTTP(S)")
 p=urlparse(url);hosts=set(allowed_hosts or [p.hostname])
 if p.scheme!="https" or p.hostname not in hosts:raise ValueError("feed host must be allowlisted HTTPS")
 opener=urllib.request.build_opener(_RedirectGuard(hosts))
 req=urllib.request.Request(url,headers={"User-Agent":"RL-K6-NewsResearch/1.0","Accept":"application/rss+xml, application/atom+xml, application/xml"})
 try:
  with opener.open(req,timeout=timeout) as response:data=response.read(max_bytes+1)
 except (urllib.error.URLError,TimeoutError,OSError) as exc:raise RuntimeError("news feed fetch failed") from exc
 if len(data)>max_bytes:raise ValueError("feed response exceeds size limit")
 return parse_rss(data,source,category,reliability)
def ingest_sources(sources,max_feeds=30):
 if not isinstance(sources,dict):raise TypeError("sources must be a mapping")
 rows=[];errors=[];count=0
 for name,cfg in sources.items():
  for url in cfg.get("feeds",[]):
   count+=1
   if count>max_feeds:return {"items":rows,"errors":errors+[{"source":name,"error":"feed limit reached"}]}
   try:rows.extend(fetch_feed(url,name,cfg.get("category"),cfg.get("reliability"),allowed_hosts=cfg.get("allowed_hosts")))
   except Exception as exc:errors.append({"source":name,"url":url,"error":str(exc)[:240]})
 return {"items":rows,"errors":errors}
