"""Closed-candle, research-only backtesting utilities."""

import math

import pandas as pd

from config.risk_config import FEE_RATE, INITIAL_CAPITAL, SLIPPAGE_RATE
from data.candle_time import filter_closed_candles


def backtest(
    candles,
    timeframe,
    initial_capital=INITIAL_CAPITAL,
    now_ms=None,
    signal_column="market_signal",
):
    """Simulate one-candle trades after closed-candle directional signals.

    Each position uses the current account equity as its notional exposure.
    This simplified model has no leverage or margin engine. A loss that would
    exhaust equity is capped at total account equity and stops the simulation.
    It is a research simulation, not an execution or liquidation model.
    """
    if isinstance(initial_capital, bool) or not isinstance(initial_capital, (int, float)):
        raise TypeError("initial_capital must be a finite positive number")
    if not math.isfinite(initial_capital) or initial_capital <= 0:
        raise ValueError("initial_capital must be a finite positive number")
    if not isinstance(signal_column, str) or not signal_column:
        raise ValueError("signal_column must be a non-empty string")

    for name, value in (("fee_rate", FEE_RATE), ("slippage_rate", SLIPPAGE_RATE)):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f"{name} must be a number")
        if not math.isfinite(value) or not 0 <= value < 1:
            raise ValueError(f"{name} must be in [0, 1)")

    closed = filter_closed_candles(candles, timeframe, now_ms=now_ms)
    required = {"timestamp", "open", "close", signal_column}
    missing = required - set(closed.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")

    if closed.columns.has_duplicates:
        raise ValueError("Input columns must be unique")
    if closed[["timestamp", "open", "close"]].map(
        lambda value: isinstance(value, bool)
    ).any().any():
        raise ValueError("Timestamp and prices cannot contain boolean values")

    closed = closed.sort_values("timestamp", kind="stable").reset_index(drop=True)
    timestamps = pd.to_numeric(closed["timestamp"], errors="coerce")
    if (
        timestamps.isna().any()
        or not timestamps.map(math.isfinite).all()
        or (timestamps < 0).any()
        or (timestamps % 1 != 0).any()
    ):
        raise ValueError("Timestamps must be finite non-negative integers")
    if len(closed) > 1 and (timestamps.diff().dropna() <= 0).any():
        raise ValueError("Timestamps must be strictly increasing")

    prices = closed[["open", "close"]].apply(pd.to_numeric, errors="coerce")
    if (
        prices.isna().any().any()
        or not prices.map(math.isfinite).all().all()
        or (prices <= 0).any().any()
    ):
        raise ValueError("Open and close prices must be finite and positive")

    capital = float(initial_capital)
    peak = capital
    max_drawdown = 0.0
    equity_curve = [capital]
    trades = []
    account_ruined = False

    for i in range(len(closed) - 1):
        signal = closed.iloc[i][signal_column]
        side = 1 if signal == "BULLISH" else -1 if signal == "BEARISH" else 0
        if not side:
            continue

        entry = float(prices.iloc[i + 1]["open"])
        exit_price = float(prices.iloc[i + 1]["close"])
        slipped_entry = entry * (1 + SLIPPAGE_RATE if side == 1 else 1 - SLIPPAGE_RATE)
        slipped_exit = exit_price * (1 - SLIPPAGE_RATE if side == 1 else 1 + SLIPPAGE_RATE)
        market_return = side * (slipped_exit / slipped_entry - 1)
        net_factor = (1 + market_return) * (1 - FEE_RATE) ** 2

        if not math.isfinite(net_factor):
            raise ValueError("Trade return overflowed the supported numeric range")

        before = capital
        # A fully collateralized research position cannot lose more than the
        # account balance in this simplified model; stop after account ruin.
        capital = max(0.0, before * net_factor)
        net_return_pct = (capital / before - 1) * 100
        trades.append({
            "signal_timestamp": closed.iloc[i]["timestamp"],
            "entry_timestamp": closed.iloc[i + 1]["timestamp"],
            "side": "long" if side == 1 else "short",
            "entry_price": entry,
            "exit_price": exit_price,
            "return_pct": net_return_pct,
            "pnl": capital - before,
            "capital_before": before,
            "capital_after": capital,
        })
        equity_curve.append(capital)
        peak = max(peak, capital)
        max_drawdown = max(max_drawdown, (peak - capital) / peak * 100)

        if capital == 0.0:
            account_ruined = True
            break

    wins = sum(trade["pnl"] > 0 for trade in trades)
    return {
        "final_capital": capital,
        "total_return_pct": (capital / float(initial_capital) - 1) * 100,
        "trades_count": len(trades),
        "win_rate_pct": wins / len(trades) * 100 if trades else 0.0,
        "max_drawdown_pct": max_drawdown,
        "equity_curve": equity_curve,
        "trades": trades,
        "account_ruined": account_ruined,
    }


run_backtest = backtest
