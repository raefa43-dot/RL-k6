"""In-memory alert lifecycle; notification delivery remains an external adapter."""
from datetime import datetime,timezone
class AlertManager:
 def __init__(self): self._active={}
 def raise_alert(self,key,severity,message,details=None):
  if not key or severity not in {"info","warning","critical"} or not message: raise ValueError("invalid alert")
  event={"key":key,"severity":severity,"message":message,"details":details or {},"created_at":datetime.now(timezone.utc).isoformat()}; self._active[key]=event; return event.copy()
 def resolve(self,key): return self._active.pop(key,None) is not None
 def active(self): return [item.copy() for item in self._active.values()]
