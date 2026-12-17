"""Volatility-aware position sizing with hard risk-budget validation."""
def calculate_position_size(equity,entry_price,stop_price,risk_fraction,max_notional=None):
    values=(equity,entry_price,stop_price,risk_fraction)
    if any(isinstance(x,bool) or not isinstance(x,(int,float)) for x in values): raise TypeError("sizing inputs must be numeric")
    if not all(__import__("math").isfinite(x) for x in values) or equity<=0 or entry_price<=0 or stop_price<=0 or not 0<risk_fraction<=1: raise ValueError("invalid sizing inputs")
    distance=abs(entry_price-stop_price)
    if distance<=0: raise ValueError("stop price must differ from entry price")
    quantity=equity*risk_fraction/distance
    if max_notional is not None:
        if isinstance(max_notional,bool) or not isinstance(max_notional,(int,float)) or max_notional<=0: raise ValueError("max_notional must be positive")
        quantity=min(quantity,max_notional/entry_price)
    return {"quantity":quantity,"notional":quantity*entry_price,"risk_amount":quantity*distance}
