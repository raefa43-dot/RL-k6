"""Portfolio-wide risk admission for concurrent research positions.
This is an allocation gate only; it never places orders or connects to an exchange.
"""
import math
from config.risk_config import MAX_OPEN_POSITIONS, MAX_PORTFOLIO_RISK_PERCENT

# The per-position cap is an explicit default until the shared config lands with the risk-sized backtester.
DEFAULT_MAX_POSITION_PERCENT = 100.0


def _finite_positive(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{field} must be a number")
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{field} must be finite and positive")
    return float(value)


def _position(raw, label):
    if not isinstance(raw, dict):
        raise TypeError(f"{label} must be a dictionary")
    symbol = raw.get("symbol")
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError(f"{label}.symbol must be a non-empty string")
    notional = _finite_positive(raw.get("position_notional"), f"{label}.position_notional")
    risk = _finite_positive(raw.get("planned_stop_risk"), f"{label}.planned_stop_risk")
    return {"symbol": symbol.strip().upper(), "position_notional": notional, "planned_stop_risk": risk}


def assess_portfolio_risk(
    candidates,
    open_positions=(),
    equity=1000.0,
    max_portfolio_risk_percent=MAX_PORTFOLIO_RISK_PERCENT,
    max_open_positions=MAX_OPEN_POSITIONS,
    max_position_percent=DEFAULT_MAX_POSITION_PERCENT,
):
    """Admit candidates in input priority order under portfolio risk limits.

    Each position must contain symbol, position_notional and planned_stop_risk.
    Existing positions consume both a position slot and portfolio risk.
    Duplicate symbols are rejected to prevent double counting. Candidates are
    never silently resized by this function.
    """
    equity = _finite_positive(equity, "equity")
    for name, value in (
        ("max_portfolio_risk_percent", max_portfolio_risk_percent),
        ("max_position_percent", max_position_percent),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f"{name} must be a number")
        if not math.isfinite(value) or not 0 < value <= 100:
            raise ValueError(f"{name} must be finite and in (0, 100]")
    if isinstance(max_open_positions, bool) or not isinstance(max_open_positions, int):
        raise TypeError("max_open_positions must be an integer")
    if max_open_positions < 1:
        raise ValueError("max_open_positions must be at least 1")

    existing = [_position(item, "open_position") for item in open_positions]
    existing_symbols = [item["symbol"] for item in existing]
    if len(existing_symbols) != len(set(existing_symbols)):
        raise ValueError("Duplicate symbols in open_positions would double-count exposure")
    if len(existing) > max_open_positions:
        raise ValueError("Existing open positions already exceed max_open_positions")

    risk_limit = equity * float(max_portfolio_risk_percent) / 100.0
    notional_limit = equity * float(max_position_percent) / 100.0
    used_risk = sum(item["planned_stop_risk"] for item in existing)
    used_slots = len(existing)
    occupied_symbols = set(existing_symbols)
    accepted, rejected = [], []

    for index, raw in enumerate(candidates):
        candidate = _position(raw, f"candidate[{index}]")
        reasons = []
        if candidate["symbol"] in occupied_symbols:
            reasons.append("duplicate_symbol")
        if candidate["position_notional"] > notional_limit + 1e-12:
            reasons.append("position_notional_limit")
        if used_slots >= max_open_positions:
            reasons.append("max_open_positions")
        if used_risk + candidate["planned_stop_risk"] > risk_limit + 1e-12:
            reasons.append("max_portfolio_risk")
        if reasons:
            rejected.append({"symbol": candidate["symbol"], "reasons": reasons})
            continue
        accepted.append(candidate)
        occupied_symbols.add(candidate["symbol"])
        used_slots += 1
        used_risk += candidate["planned_stop_risk"]

    return {
        "accepted": accepted,
        "rejected": rejected,
        "equity": equity,
        "risk_limit": risk_limit,
        "planned_risk": used_risk,
        "risk_used_percent": used_risk / equity * 100.0,
        "open_positions_after_admission": used_slots,
        "max_open_positions": max_open_positions,
        "position_notional_limit": notional_limit,
    }


evaluate_portfolio_risk = assess_portfolio_risk
