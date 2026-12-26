"""Closed-candle, risk-sized, research-only backtesting utilities."""

import math
import pandas as pd

from config.risk_config import (
    FEE_RATE,
    INITIAL_CAPITAL,
    MAX_POSITION_PERCENT,
    RISK_PER_TRADE_PERCENT,
    SLIPPAGE_RATE,
)
from data.candle_time import filter_closed_candles


def backtest(
    candles,
    timeframe,
    initial_capital=INITIAL_CAPITAL,
    now_ms=None,
    signal_column="market_signal",
    allow_short=False,
    risk_per_trade_percent=RISK_PER_TRADE_PERCENT,
    stop_loss_atr_multiple=2.0,
    max_position_percent=MAX_POSITION_PERCENT,
):
    """Backtest closed-candle signals with ATR stops and risk-based sizing.

    The signal is read from a closed candle and entered at the next candle open.
    Position size is capped by both the configured risk budget and maximum
    notional exposure. A stop is evaluated against the next candle's OHLC range.
    Spot-compatible long-only behavior is the default; shorts require opt-in.
    """
    if isinstance(initial_capital, bool) or not isinstance(initial_capital, (int, float)):
        raise TypeError("initial_capital must be a finite positive number")
    if not math.isfinite(initial_capital) or initial_capital <= 0:
        raise ValueError("initial_capital must be a finite positive number")
    for name, value in (
        ("fee_rate", FEE_RATE),
        ("slippage_rate", SLIPPAGE_RATE),
        ("risk_per_trade_percent", risk_per_trade_percent),
        ("stop_loss_atr_multiple", stop_loss_atr_multiple),
        ("max_position_percent", max_position_percent),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f"{name} must be a number")
        if not math.isfinite(value):
            raise ValueError(f"{name} must be finite")
    if not 0 <= FEE_RATE < 1 or not 0 <= SLIPPAGE_RATE < 1:
        raise ValueError("fee_rate and slippage_rate must be in [0, 1)")
    if not 0 < risk_per_trade_percent <= 100:
        raise ValueError("risk_per_trade_percent must be in (0, 100]")
    if stop_loss_atr_multiple <= 0:
        raise ValueError("stop_loss_atr_multiple must be positive")
    if not 0 < max_position_percent <= 100:
        raise ValueError("max_position_percent must be in (0, 100]")
    if not isinstance(allow_short, bool):
        raise TypeError("allow_short must be a boolean")

    closed = filter_closed_candles(candles, timeframe, now_ms=now_ms)
    required = {
        "timestamp", "open", "high", "low", "close", "atr_14", signal_column,
    }
    missing = required - set(closed.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")
    closed = closed.sort_values("timestamp", kind="stable").reset_index(drop=True)
    if len(closed) > 1 and (
        pd.to_numeric(closed["timestamp"], errors="coerce").diff().dropna() <= 0
    ).any():
        raise ValueError("Timestamps must be strictly increasing")

    price_columns = ["open", "high", "low", "close"]
    prices = closed[price_columns].apply(pd.to_numeric, errors="coerce")
    if (
        prices.isna().any().any()
        or not prices.map(math.isfinite).all().all()
        or (prices <= 0).any().any()
    ):
        raise ValueError("OHLC prices must be finite and positive")
    invalid_ohlc = (
        (prices["high"] < prices[["open", "close"]].max(axis=1))
        | (prices["low"] > prices[["open", "close"]].min(axis=1))
        | (prices["high"] < prices["low"])
    )
    if invalid_ohlc.any():
        raise ValueError("Invalid OHLC candle range")

    atr = pd.to_numeric(closed["atr_14"], errors="coerce")
    capital = float(initial_capital)
    peak = capital
    max_drawdown = 0.0
    equity_curve = [capital]
    trades = []

    for i in range(len(closed) - 1):
        signal = closed.iloc[i][signal_column]
        side = 1 if signal == "BULLISH" else -1 if allow_short and signal == "BEARISH" else 0
        if not side:
            continue

        signal_atr = float(atr.iloc[i]) if pd.notna(atr.iloc[i]) else float("nan")
        if not math.isfinite(signal_atr) or signal_atr <= 0:
            raise ValueError("A valid positive atr_14 is required for every actionable signal")

        entry = float(prices.iloc[i + 1]["open"])
        stop_distance = signal_atr * float(stop_loss_atr_multiple)
        if stop_distance >= entry:
            raise ValueError("ATR stop distance must be smaller than entry price")
        stop_price = entry - stop_distance if side == 1 else entry + stop_distance

        risk_budget = capital * float(risk_per_trade_percent) / 100.0
        estimated_entry = entry * (1 + SLIPPAGE_RATE if side == 1 else 1 - SLIPPAGE_RATE)
        estimated_stop_exit = stop_price * (1 - SLIPPAGE_RATE if side == 1 else 1 + SLIPPAGE_RATE)
        estimated_stop_loss_per_unit = (
            side * (estimated_entry - estimated_stop_exit)
            + FEE_RATE * (estimated_entry + estimated_stop_exit)
        )
        if not math.isfinite(estimated_stop_loss_per_unit) or estimated_stop_loss_per_unit <= 0:
            raise ValueError("Estimated stop-loss cost per unit must be finite and positive")
        risk_limited_notional = risk_budget * entry / estimated_stop_loss_per_unit
        exposure_cap = capital * float(max_position_percent) / 100.0
        position_notional = min(risk_limited_notional, exposure_cap)
        quantity = position_notional / entry
        planned_stop_risk = quantity * estimated_stop_loss_per_unit
        if not math.isfinite(quantity) or quantity <= 0:
            raise ValueError("Calculated position size is invalid")

        next_candle = prices.iloc[i + 1]
        exit_price = float(next_candle["close"])
        exit_reason = "candle_close"
        if side == 1 and float(next_candle["low"]) <= stop_price:
            exit_price = min(float(next_candle["open"]), stop_price)
            exit_reason = "stop_loss"
        elif side == -1 and float(next_candle["high"]) >= stop_price:
            exit_price = max(float(next_candle["open"]), stop_price)
            exit_reason = "stop_loss"

        slipped_entry = entry * (1 + SLIPPAGE_RATE if side == 1 else 1 - SLIPPAGE_RATE)
        slipped_exit = exit_price * (1 - SLIPPAGE_RATE if side == 1 else 1 + SLIPPAGE_RATE)
        gross_pnl = side * quantity * (slipped_exit - slipped_entry)
        fees_paid = quantity * (slipped_entry + slipped_exit) * FEE_RATE
        net_pnl = gross_pnl - fees_paid
        before = capital
        capital += net_pnl

        trades.append({
            "signal_timestamp": closed.iloc[i]["timestamp"],
            "entry_timestamp": closed.iloc[i + 1]["timestamp"],
            "side": "long" if side == 1 else "short",
            "entry_price": entry,
            "exit_price": exit_price,
            "exit_reason": exit_reason,
            "quantity": quantity,
            "position_notional": position_notional,
            "risk_budget": risk_budget,
            "planned_stop_risk": planned_stop_risk,
            "stop_loss_price": stop_price,
            "fees_paid": fees_paid,
            "return_pct": net_pnl / position_notional * 100.0,
            "equity_return_pct": net_pnl / before * 100.0 if before else 0.0,
            "pnl": net_pnl,
            "capital_before": before,
            "capital_after": capital,
        })
        equity_curve.append(capital)
        peak = max(peak, capital)
        max_drawdown = max(max_drawdown, (peak - capital) / peak * 100.0 if peak > 0 else 100.0)

    wins = sum(trade["pnl"] > 0 for trade in trades)
    return {
        "final_capital": capital,
        "total_return_pct": (capital / float(initial_capital) - 1.0) * 100.0,
        "trades_count": len(trades),
        "win_rate_pct": wins / len(trades) * 100.0 if trades else 0.0,
        "max_drawdown_pct": max_drawdown,
        "risk_per_trade_percent": float(risk_per_trade_percent),
        "stop_loss_atr_multiple": float(stop_loss_atr_multiple),
        "max_position_percent": float(max_position_percent),
        "equity_curve": equity_curve,
        "trades": trades,
    }


run_backtest = backtest
