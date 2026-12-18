"""Comparable experiment ranking with explicit metric direction."""
import math
def rank_experiments(records,metric,maximize=True):
 if not isinstance(records,(list,tuple)) or not records: raise ValueError("records must be non-empty")
 selected=[]
 for record in records:
  value=record.get("metrics",{}).get(metric)
  if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value): continue
  selected.append({"name":record.get("name"),"value":float(value),"parameter_hash":record.get("parameter_hash")})
 if not selected: raise ValueError(f"no comparable values for {metric}")
 return sorted(selected,key=lambda row:row["value"],reverse=maximize)
