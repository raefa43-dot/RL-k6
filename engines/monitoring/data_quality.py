"""Structural OHLCV quality checks."""
import pandas as pd
def inspect_ohlcv(frame,max_missing_fraction=0.0):
 required=["timestamp","open","high","low","close","volume"]
 if not isinstance(frame,pd.DataFrame): raise TypeError("frame must be DataFrame")
 missing=[c for c in required if c not in frame]
 if missing: raise ValueError(f"missing columns: {missing}")
 if isinstance(max_missing_fraction,bool) or not isinstance(max_missing_fraction,(int,float)) or not 0<=max_missing_fraction<1: raise ValueError("invalid missing fraction")
 data=frame[required].apply(pd.to_numeric,errors="coerce"); invalid=int(data.isna().any(axis=1).sum()); duplicates=int(data.timestamp.duplicated().sum()); ordered=bool(data.timestamp.is_monotonic_increasing)
 p=data[["open","high","low","close"]]; bad=int(((p.high<p[["open","close","low"]].max(axis=1))|(p.low>p[["open","close","high"]].min(axis=1))).sum())
 return {"rows":len(data),"invalid_rows":invalid,"duplicate_timestamps":duplicates,"timestamps_ordered":ordered,"invalid_ohlc_rows":bad,"acceptable":invalid/max(len(data),1)<=max_missing_fraction and duplicates==0 and ordered and bad==0}
