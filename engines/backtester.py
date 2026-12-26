"""Closed-candle, research-only backtesting utilities."""

import math
import pandas as pd
from config.risk_config import FEE_RATE, INITIAL_CAPITAL, SLIPPAGE_RATE
from data.candle_time import filter_closed_candles

def backtest(candles, timeframe, initial_capital=INITIAL_CAPITAL, now_ms=None, signal_column="market_signal", allow_short=False):
    """Simulate one-candle trades from directional signals.

    Bearish signals are ignored by default for Spot-compatible long-only results.
    Set allow_short=True only for explicitly requested long/short research.

    A signal on a closed candle is acted on at the next candle's open, and
    the position is closed at that candle's close.
    """
    if isinstance(initial_capital, bool) or not isinstance(initial_capital, (int, float)):
        raise TypeError("initial_capital must be a finite positive number")
    if not math.isfinite(initial_capital) or initial_capital <= 0:
        raise ValueError("initial_capital must be a finite positive number")
    for name, value in (("fee_rate", FEE_RATE), ("slippage_rate", SLIPPAGE_RATE)):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f"{name} must be a number")
        if not math.isfinite(value) or not 0 <= value < 1:
            raise ValueError(f"{name} must be in [0, 1)")
    if not isinstance(allow_short, bool):
        raise TypeError("allow_short must be a boolean")
    closed = filter_closed_candles(candles, timeframe, now_ms=now_ms)
    required = {"timestamp", "open", "close", signal_column}
    missing = required - set(closed.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")
    closed = closed.sort_values("timestamp", kind="stable").reset_index(drop=True)
    if len(closed) > 1 and (pd.to_numeric(closed["timestamp"], errors="coerce").diff().dropna() <= 0).any():
        raise ValueError("Timestamps must be strictly increasing")
    prices = closed[["open", "close"]].apply(pd.to_numeric, errors="coerce")
    if prices.isna().any().any() or not prices.map(math.isfinite).all().all() or (prices <= 0).any().any():
        raise ValueError("Open and close prices must be finite and positive")
    capital = float(initial_capital)
    peak = capital
    max_drawdown = 0.0
    equity_curve = [capital]
    trades = []
    for i in range(len(closed) - 1):
        signal = closed.iloc[i][signal_column]
        # Binance Spot is long-only by default; short simulation is explicit research mode.
        side = 1 if signal == "BULLISH" else -1 if allow_short and signal == "BEARISH" else 0
        if not side:
            continue
        entry = float(prices.iloc[i + 1]["open"])
        exit_price = float(prices.iloc[i + 1]["close"])
        slipped_entry = entry * (1 + SLIPPAGE_RATE if side == 1 else 1 - SLIPPAGE_RATE)
        slipped_exit = exit_price * (1 - SLIPPAGE_RATE if side == 1 else 1 + SLIPPAGE_RATE)
        market_return = side * (slipped_exit / slipped_entry - 1)
        net_factor = (1 + market_return) * (1 - FEE_RATE) ** 2
        net_return_pct = (net_factor - 1) * 100
        before = capital
        capital *= net_factor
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
    wins = sum(trade["pnl"] > 0 for trade in trades)
    return {
        "final_capital": capital,
        "total_return_pct": (capital / float(initial_capital) - 1) * 100,
        "trades_count": len(trades),
        "win_rate_pct": wins / len(trades) * 100 if trades else 0.0,
        "max_drawdown_pct": max_drawdown,
        "equity_curve": equity_curve,
        "trades": trades,
    }

run_backtest = backtest
