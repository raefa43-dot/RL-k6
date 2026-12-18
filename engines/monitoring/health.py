"""Dependency-free subsystem health snapshots."""
from datetime import datetime,timezone
def health_snapshot(checks):
 if not isinstance(checks,dict) or not checks: raise ValueError("checks must be a non-empty mapping")
 results={}
 for name,fn in checks.items():
  if not isinstance(name,str) or not name or not callable(fn): raise ValueError("checks map names to callables")
  try:
   value=fn(); results[name]={"status":"ok" if value is not False else "failed","detail":None}
  except Exception as exc: results[name]={"status":"failed","detail":f"{type(exc).__name__}: {exc}"}
 return {"status":"ok" if all(v["status"]=="ok" for v in results.values()) else "degraded","checked_at":datetime.now(timezone.utc).isoformat(),"checks":results}
