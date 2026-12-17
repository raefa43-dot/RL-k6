"""Append-only JSONL experiment ledger with parameter fingerprints."""
import hashlib,json
from datetime import datetime,timezone
from pathlib import Path
class ExperimentTracker:
 def __init__(self,path="reports/experiments.jsonl"): self.path=Path(path)
 def log(self,name,parameters,metrics,revision=None):
  if not isinstance(name,str) or not name.strip() or not isinstance(parameters,dict) or not isinstance(metrics,dict): raise ValueError("name, parameters and metrics are required")
  encoded=json.dumps(parameters,sort_keys=True,separators=(",",":"),allow_nan=False); fingerprint=hashlib.sha256(encoded.encode()).hexdigest()
  record={"name":name,"parameters":parameters,"parameter_hash":fingerprint,"metrics":metrics,"revision":revision,"logged_at":datetime.now(timezone.utc).isoformat()}
  json.dumps(record,allow_nan=False); self.path.parent.mkdir(parents=True,exist_ok=True)
  with self.path.open("a",encoding="utf-8") as out: out.write(json.dumps(record,ensure_ascii=False,allow_nan=False)+"\n")
  return record
 def read(self): return [json.loads(line) for line in self.path.read_text("utf-8").splitlines() if line.strip()] if self.path.exists() else []
