"""JSON-safe performance statistics derived from simulated trade records."""

import math
from numbers import Real


def calculate_performance_report(trades):
    """Calculate trade-level performance without emitting non-finite JSON values."""
    if trades is None:
        raise TypeError("trades must be an iterable of trade records")
    trades = list(trades)
    pnls = []
    for trade in trades:
        if not isinstance(trade, dict) or "pnl" not in trade:
            raise ValueError("Each trade must be a mapping containing pnl")
        pnl = trade["pnl"]
        if isinstance(pnl, bool) or not isinstance(pnl, Real) or not math.isfinite(float(pnl)):
            raise ValueError("Trade pnl values must be finite numbers")
        pnls.append(float(pnl))

    wins = [pnl for pnl in pnls if pnl > 0]
    losses = [pnl for pnl in pnls if pnl < 0]
    breakeven = sum(pnl == 0 for pnl in pnls)
    gross_profit = math.fsum(wins)
    gross_loss = -math.fsum(losses)
    profit_factor = gross_profit / gross_loss if gross_loss else None

    streak = max_streak = 0
    for pnl in pnls:
        if pnl < 0:
            streak += 1
            max_streak = max(max_streak, streak)
        else:
            streak = 0

    average_win = math.fsum(wins) / len(wins) if wins else 0.0
    average_loss = math.fsum(losses) / len(losses) if losses else 0.0
    payoff_ratio = average_win / abs(average_loss) if average_loss else None
    trade_count = len(pnls)

    return {
        "trades_count": trade_count,
        "wins": len(wins),
        "losses": len(losses),
        "breakeven": breakeven,
        "win_rate_pct": len(wins) / trade_count * 100 if trade_count else 0.0,
        "gross_profit": gross_profit,
        "gross_loss": gross_loss,
        "net_profit": math.fsum(pnls),
        "profit_factor": profit_factor,
        "profit_factor_status": "finite" if profit_factor is not None else (
            "no_losses" if gross_profit > 0 else "no_profit_or_loss"
        ),
        "expectancy_per_trade": math.fsum(pnls) / trade_count if trade_count else 0.0,
        "average_win": average_win,
        "average_loss": average_loss,
        "payoff_ratio": payoff_ratio,
        "max_consecutive_losses": max_streak,
    }


performance_report = calculate_performance_report
