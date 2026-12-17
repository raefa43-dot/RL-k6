"""Risk-budget position sizing with finite-input and notional-cap validation."""
import math

def calculate_position_size(equity, entry_price, stop_price, risk_fraction, max_notional=None):
    values = (equity, entry_price, stop_price, risk_fraction)
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in values):
        raise TypeError("sizing inputs must be numeric")
    if not all(math.isfinite(x) for x in values):
        raise ValueError("sizing inputs must be finite")
    if equity <= 0 or entry_price <= 0 or stop_price <= 0 or not 0 < risk_fraction <= 1:
        raise ValueError("invalid sizing inputs")
    distance = abs(entry_price - stop_price)
    if distance <= 0:
        raise ValueError("stop price must differ from entry price")
    if max_notional is not None:
        if isinstance(max_notional, bool) or not isinstance(max_notional, (int, float)):
            raise TypeError("max_notional must be numeric")
        if not math.isfinite(max_notional) or max_notional <= 0:
            raise ValueError("max_notional must be finite and positive")
    risk_budget = equity * risk_fraction
    if not math.isfinite(risk_budget):
        raise ValueError("calculated risk budget exceeds numeric limits")
    quantity = risk_budget / distance
    if max_notional is not None:
        quantity = min(quantity, max_notional / entry_price)
    notional = quantity * entry_price
    risk_amount = quantity * distance
    if not all(math.isfinite(x) for x in (quantity, notional, risk_amount)):
        raise ValueError("calculated position size exceeds numeric limits")
    return {"quantity": quantity, "notional": notional, "risk_amount": risk_amount,
            "risk_budget": risk_budget, "risk_budget_utilization": risk_amount / risk_budget}
