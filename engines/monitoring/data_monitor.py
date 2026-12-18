"""Named monitoring facade for OHLCV ingestion quality."""
from .data_quality import inspect_ohlcv
def check_market_data(frame,max_missing_fraction=0.0):
 report=inspect_ohlcv(frame,max_missing_fraction=max_missing_fraction)
 return {"status":"ok" if report["acceptable"] else "degraded","quality":report}
