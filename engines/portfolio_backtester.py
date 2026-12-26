"""Shared-equity concurrent multi-symbol Spot backtester (research only)."""
import math
import pandas as pd
from config.risk_config import (
    FEE_RATE, INITIAL_CAPITAL, MAX_OPEN_POSITIONS, MAX_PORTFOLIO_RISK_PERCENT,
    MAX_POSITION_PERCENT, RISK_PER_TRADE_PERCENT, SLIPPAGE_RATE,
)
from data.candle_time import filter_closed_candles
from engines.portfolio_risk import assess_portfolio_risk


def portfolio_backtest(market_data, timeframe, initial_capital=INITIAL_CAPITAL,
                       now_ms=None, signal_column="market_signal",
                       risk_per_trade_percent=RISK_PER_TRADE_PERCENT,
                       stop_loss_atr_multiple=2.0,
                       max_portfolio_risk_percent=MAX_PORTFOLIO_RISK_PERCENT,
                       max_open_positions=MAX_OPEN_POSITIONS,
                       max_position_percent=MAX_POSITION_PERCENT):
    """Admit same-timestamp signals as a portfolio batch using shared equity.

    Each signal is read from a closed candle, entered at the next candle open,
    and exited on that candle's close or ATR stop, matching engines.backtester.
    """
    if not isinstance(market_data, dict) or not market_data:
        raise ValueError("market_data must be a non-empty mapping")
    values = (initial_capital, risk_per_trade_percent, stop_loss_atr_multiple,
              max_portfolio_risk_percent, max_position_percent)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in values):
        raise ValueError("Portfolio parameters must be finite numbers")
    if initial_capital <= 0 or not 0 < risk_per_trade_percent <= 100:
        raise ValueError("Invalid capital or per-trade risk")
    if stop_loss_atr_multiple <= 0 or not 0 < max_portfolio_risk_percent <= 100:
        raise ValueError("Invalid stop multiple or portfolio risk limit")
    if not 0 < max_position_percent <= 100:
        raise ValueError("max_position_percent must be in (0, 100]")
    if isinstance(max_open_positions, bool) or not isinstance(max_open_positions, int) or max_open_positions < 1:
        raise ValueError("max_open_positions must be a positive integer")
    if not 0 <= FEE_RATE < 1 or not 0 <= SLIPPAGE_RATE < 1:
        raise ValueError("Invalid configured transaction costs")

    events, normalized = {}, set()
    for raw_symbol, raw in market_data.items():
        if not isinstance(raw_symbol, str) or not raw_symbol.strip():
            raise ValueError("Symbols must be non-empty strings")
        symbol = raw_symbol.strip().upper()
        if symbol in normalized:
            raise ValueError("Duplicate normalized symbols are not allowed")
        normalized.add(symbol)
        frame = filter_closed_candles(raw, timeframe, now_ms=now_ms).copy()
        required = {"timestamp", "open", "high", "low", "close", "atr_14", signal_column}
        missing = required - set(frame.columns)
        if missing:
            raise ValueError(f"{symbol} missing columns: {sorted(missing)}")
        frame = frame.sort_values("timestamp", kind="stable").reset_index(drop=True)
        if frame.empty:
            raise ValueError(f"{symbol} has no closed candles")
        ts = pd.to_numeric(frame["timestamp"], errors="coerce")
        if ts.isna().any() or ts.duplicated().any() or (ts.diff().dropna() <= 0).any():
            raise ValueError(f"{symbol} timestamps must be valid and strictly increasing")
        for col in ("open", "high", "low", "close"):
            frame[col] = pd.to_numeric(frame[col], errors="coerce")
        p = frame[["open", "high", "low", "close"]].to_numpy(dtype=float)
        if not all(math.isfinite(float(x)) and float(x) > 0 for x in p.flat):
            raise ValueError(f"{symbol} has invalid OHLC prices")
        if ((frame.high < frame[["open", "close"]].max(axis=1)) |
            (frame.low > frame[["open", "close"]].min(axis=1)) |
            (frame.high < frame.low)).any():
            raise ValueError(f"{symbol} has invalid OHLC range")
        for i in range(len(frame) - 1):
            if frame.iloc[i][signal_column] == "BULLISH":
                row = frame.iloc[i + 1]
                events.setdefault(int(row.timestamp), []).append({
                    "symbol": symbol, "signal_timestamp": int(frame.iloc[i].timestamp),
                    "entry_timestamp": int(row.timestamp), "entry": float(row.open),
                    "row": row, "atr": float(frame.iloc[i].atr_14) if pd.notna(frame.iloc[i].atr_14) else float("nan"),
                })

    equity, peak, max_dd = float(initial_capital), float(initial_capital), 0.0
    trades, rejected = [], []
    curve = [{"timestamp": None, "equity": equity}]
    peak_concurrent = 0
    for timestamp in sorted(events):
        sized, meta = [], {}
        for c in sorted(events[timestamp], key=lambda x: x["symbol"]):
            entry, atr = c["entry"], c["atr"]
            if not math.isfinite(atr) or atr <= 0 or atr * stop_loss_atr_multiple >= entry:
                rejected.append({"symbol": c["symbol"], "timestamp": timestamp, "reasons": ["invalid_atr_or_stop"]})
                continue
            stop = entry - atr * stop_loss_atr_multiple
            se, sx = entry * (1 + SLIPPAGE_RATE), stop * (1 - SLIPPAGE_RATE)
            loss_unit = se - sx + FEE_RATE * (se + sx)
            budget = equity * risk_per_trade_percent / 100
            notional = min(budget * entry / loss_unit, equity * max_position_percent / 100)
            qty, risk = notional / entry, notional / entry * loss_unit
            sized.append({"symbol": c["symbol"], "position_notional": notional, "planned_stop_risk": risk})
            meta[c["symbol"]] = {**c, "stop": stop, "qty": qty, "notional": notional, "budget": budget, "risk": risk}

        if not sized:
            continue
        gate = assess_portfolio_risk(
            sized, equity=equity, max_portfolio_risk_percent=max_portfolio_risk_percent,
            max_open_positions=max_open_positions, max_position_percent=max_position_percent,
        )
        rejected.extend({"symbol": x["symbol"], "timestamp": timestamp, "reasons": x["reasons"]} for x in gate["rejected"])
        accepted = gate["accepted"]
        peak_concurrent = max(peak_concurrent, len(accepted))
        batch = []
        for item in accepted:
            m, row = meta[item["symbol"]], meta[item["symbol"]]["row"]
            stop = m["stop"]
            exit_price, reason = float(row.close), "candle_close"
            if float(row.low) <= stop:
                exit_price, reason = min(float(row.open), stop), "stop_loss"
            se, sx = m["entry"] * (1 + SLIPPAGE_RATE), exit_price * (1 - SLIPPAGE_RATE)
            fees = m["qty"] * (se + sx) * FEE_RATE
            pnl = m["qty"] * (sx - se) - fees
            batch.append({
                "symbol": item["symbol"], "signal_timestamp": m["signal_timestamp"],
                "entry_timestamp": timestamp, "entry_price": m["entry"], "exit_price": exit_price,
                "exit_reason": reason, "quantity": m["qty"], "position_notional": m["notional"],
                "risk_budget": m["budget"], "planned_stop_risk": m["risk"],
                "stop_loss_price": stop, "fees_paid": fees, "pnl": pnl,
            })
        # Batch sizing uses the same pre-entry equity; realize all outcomes together.
        batch_pnl = sum(t["pnl"] for t in batch)
        before = equity
        equity += batch_pnl
        for t in batch:
            t["capital_before"] = before
            t["capital_after"] = equity
            t["return_pct"] = t["pnl"] / t["position_notional"] * 100
        trades.extend(batch)
        if batch:
            peak = max(peak, equity)
            max_dd = max(max_dd, (peak - equity) / peak * 100 if peak > 0 else 100)
            curve.append({"timestamp": timestamp, "equity": equity})

    trades.sort(key=lambda t: (t["entry_timestamp"], t["symbol"]))
    wins = sum(t["pnl"] > 0 for t in trades)
    return {
        "initial_capital": float(initial_capital), "final_capital": equity,
        "total_return_pct": (equity / initial_capital - 1) * 100,
        "trades_count": len(trades), "win_rate_pct": wins / len(trades) * 100 if trades else 0.0,
        "max_drawdown_pct": max_dd, "risk_per_trade_percent": float(risk_per_trade_percent),
        "max_portfolio_risk_percent": float(max_portfolio_risk_percent),
        "max_open_positions": max_open_positions, "max_position_percent": float(max_position_percent),
        "peak_concurrent_positions": peak_concurrent, "equity_curve": curve,
        "trades": trades, "rejected": rejected,
    }


run_portfolio_backtest = portfolio_backtest
