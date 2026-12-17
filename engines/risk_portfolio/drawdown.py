"""Equity drawdown calculation and stop-threshold assessment."""
import math

def assess_drawdown(equity_curve, max_drawdown_pct):
    try:
        values = list(equity_curve)
    except TypeError as exc:
        raise TypeError("equity_curve must be an iterable of equity values") from exc
    if not values:
        raise ValueError("equity_curve must not be empty")
    if isinstance(max_drawdown_pct, bool) or not isinstance(max_drawdown_pct, (int, float)):
        raise TypeError("max_drawdown_pct must be numeric")
    if not math.isfinite(max_drawdown_pct) or not 0 < max_drawdown_pct <= 100:
        raise ValueError("max_drawdown_pct must be finite and in (0,100]")
    peak = -math.inf
    worst = 0.0
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError("equity values must be finite positive numbers")
        peak = max(peak, value)
        worst = max(worst, (peak - value) / peak * 100)
    return {"max_drawdown_pct": worst, "limit_pct": float(max_drawdown_pct),
            "breached": worst >= max_drawdown_pct, "observations": len(values)}
