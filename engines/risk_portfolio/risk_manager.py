"""Central pre-trade risk gate. Returns decisions only; never submits orders."""
import math
from .position_sizing import calculate_position_size
from .exposure import calculate_exposure
from .drawdown import assess_drawdown

def _finite_number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return float(value)

class RiskManager:
    def __init__(self, max_risk_fraction=0.005, max_gross_exposure_fraction=1.0, max_drawdown_pct=20.0):
        limits = (
            ("max_risk_fraction", max_risk_fraction, 0 < _finite_number(max_risk_fraction, "max_risk_fraction") <= 1),
            ("max_gross_exposure_fraction", max_gross_exposure_fraction, 0 < _finite_number(max_gross_exposure_fraction, "max_gross_exposure_fraction") <= 10),
            ("max_drawdown_pct", max_drawdown_pct, 0 < _finite_number(max_drawdown_pct, "max_drawdown_pct") <= 100),
        )
        if not all(valid for _, _, valid in limits):
            raise ValueError("invalid risk limits")
        self.max_risk_fraction = float(max_risk_fraction)
        self.max_gross_exposure_fraction = float(max_gross_exposure_fraction)
        self.max_drawdown_pct = float(max_drawdown_pct)

    def evaluate(self, equity, entry_price, stop_price, positions, mark_prices, equity_curve):
        equity = _finite_number(equity, "equity")
        if equity <= 0:
            raise ValueError("equity must be positive")
        sizing = calculate_position_size(equity, entry_price, stop_price, self.max_risk_fraction)
        exposure = calculate_exposure(positions, mark_prices)
        drawdown = assess_drawdown(equity_curve, self.max_drawdown_pct)
        projected_notional = exposure["gross_exposure"] + sizing["notional"]
        projected = projected_notional / equity
        reasons = []
        if not math.isfinite(projected):
            raise ValueError("projected gross exposure exceeds numeric limits")
        if projected > self.max_gross_exposure_fraction:
            reasons.append("GROSS_EXPOSURE_LIMIT")
        if drawdown["breached"]:
            reasons.append("DRAWDOWN_LIMIT")
        return {"approved": not reasons, "reasons": reasons, "sizing": sizing,
                "exposure": exposure, "projected_gross_exposure_fraction": projected,
                "drawdown": drawdown, "live_orders": False}
