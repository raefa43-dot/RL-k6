"""Performance statistics derived from simulated trade records."""

import math

def calculate_performance_report(trades):
    """Return profit factor, mean trade PnL, and longest losing streak."""
    if trades is None:
        raise TypeError("trades must be an iterable of trade records")
    trades = list(trades)
    pnls = []
    for trade in trades:
        if not isinstance(trade, dict) or "pnl" not in trade:
            raise ValueError("Each trade must be a mapping containing pnl")
        pnl = trade["pnl"]
        if isinstance(pnl, bool) or not isinstance(pnl, (int, float)) or not math.isfinite(pnl):
            raise ValueError("Trade pnl values must be finite numbers")
        pnls.append(float(pnl))
    gross_profit = sum(pnl for pnl in pnls if pnl > 0)
    gross_loss = -sum(pnl for pnl in pnls if pnl < 0)
    profit_factor = gross_profit / gross_loss if gross_loss else (math.inf if gross_profit else 0.0)
    streak = max_streak = 0
    for pnl in pnls:
        if pnl < 0:
            streak += 1
            max_streak = max(max_streak, streak)
        else:
            streak = 0
    return {
        "profit_factor": profit_factor,
        "expectancy_per_trade": sum(pnls) / len(pnls) if pnls else 0.0,
        "max_consecutive_losses": max_streak,
    }

performance_report = calculate_performance_report
