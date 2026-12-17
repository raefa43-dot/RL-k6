"""Equity drawdown calculation and stop threshold assessment."""
import math
def assess_drawdown(equity_curve,max_drawdown_pct):
    values=list(equity_curve)
    if not values: raise ValueError("equity_curve must not be empty")
    if isinstance(max_drawdown_pct,bool) or not isinstance(max_drawdown_pct,(int,float)) or not 0<max_drawdown_pct<=100: raise ValueError("max_drawdown_pct must be in (0,100]")
    peak=-math.inf; worst=0.0
    for value in values:
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<=0: raise ValueError("equity values must be finite and positive")
        peak=max(peak,value); worst=max(worst,(peak-value)/peak*100)
    return {"max_drawdown_pct":worst,"limit_pct":float(max_drawdown_pct),"breached":worst>=max_drawdown_pct}
