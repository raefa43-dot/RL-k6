"""Concurrent multi-symbol, research-only Spot portfolio backtester.

Signals are read from closed candles and entered at the next candle open.
Each simulated position is held through the next candle and exits at its close
or ATR stop. Portfolio admission is evaluated against shared equity and open
positions; this module never connects to an exchange or places orders.
"""
import math

import pandas as pd

from config.risk_config import (
    FEE_RATE, INITIAL_CAPITAL, MAX_OPEN_POSITIONS,
    MAX_PORTFOLIO_RISK_PERCENT, MAX_POSITION_PERCENT,
    RISK_PER_TRADE_PERCENT, SLIPPAGE_RATE,
)
from data.candle_time import filter_closed_candles
from engines.portfolio_risk import assess_portfolio_risk


def portfolio_backtest(
    market_data,
    timeframe,
    initial_capital=INITIAL_CAPITAL,
    now_ms=None,
    signal_column="market_signal",
    risk_per_trade_percent=RISK_PER_TRADE_PERCENT,
    stop_loss_atr_multiple=2.0,
    max_portfolio_risk_percent=MAX_PORTFOLIO_RISK_PERCENT,
    max_open_positions=MAX_OPEN_POSITIONS,
    max_position_percent=MAX_POSITION_PERCENT,
):
    """Simulate simultaneous long-only Spot positions across symbol DataFrames.

    market_data is {symbol: DataFrame}; candidates sharing an entry timestamp
    are considered in sorted-symbol order for deterministic admission priority.
    Positions exit at the next candle close or at an intrabar ATR stop.
    """
    if not isinstance(market_data, dict) or not market_data:
        raise ValueError("market_data must be a non-empty symbol-to-DataFrame mapping")
    for name, value in (
        ("initial_capital", initial_capital),
        ("risk_per_trade_percent", risk_per_trade_percent),
        ("stop_loss_atr_multiple", stop_loss_atr_multiple),
        ("max_portfolio_risk_percent", max_portfolio_risk_percent),
        ("max_position_percent", max_position_percent),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"{name} must be finite numeric")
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

    prepared = {}
    events = {}
    for symbol, raw in market_data.items():
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("Every market data key must be a non-empty symbol")
        data = filter_closed_candles(raw, timeframe, now_ms=now_ms).copy()
        required = {"timestamp", "open", "high", "low", "close", "atr_14", signal_column}
        missing = required - set(data.columns)
        if missing:
            raise ValueError(f"{symbol} missing columns: {sorted(missing)}")
        data = data.sort_values("timestamp", kind="stable").reset_index(drop=True)
        if data.empty:
            continue
        if data["timestamp"].duplicated().any():
            raise ValueError(f"{symbol} contains duplicate timestamps")
        for col in ("open", "high", "low", "close"):
            data[col] = pd.to_numeric(data[col], errors="coerce")
        prices = data[["open", "high", "low", "close"]].to_numpy(dtype=float)
        if not all(math.isfinite(float(v)) and float(v) > 0 for v in prices.flat):
            raise ValueError(f"{symbol} has invalid OHLC prices")
        if ((data["high"] < data[["open", "close"]].max(axis=1)) |
            (data["low"] > data[["open", "close"]].min(axis=1)) |
            (data["high"] < data["low"])).any():
            raise ValueError(f"{symbol} has invalid OHLC range")
        prepared[symbol.strip().upper()] = data

    if len(prepared) != len(market_data):
        # Empty symbol histories are ignored, but duplicate normalized symbols are not.
        if len({str(k).strip().upper() for k in market_data}) != len(market_data):
            raise ValueError("Duplicate normalized symbols are not allowed")

    for symbol, data in prepared.items():
        for i in range(len(data) - 1):
            signal = data.iloc[i][signal_column]
            if signal != "BULLISH":
                continue
            entry_row, exit_row = data.iloc[i + 1], data.iloc[i + 1]
            entry_ts = int(entry_row["timestamp"])
            events.setdefault(entry_ts, []).append({
                "symbol": symbol, "signal_ts": int(data.iloc[i]["timestamp"]),
                "entry": float(entry_row["open"]), "exit_row": exit_row,
                "atr": float(data.iloc[i]["atr_14"]) if pd.notna(data.iloc[i]["atr_14"]) else float("nan"),
            })

    equity = float(initial_capital)
    peak = equity
    max_drawdown = 0.0
    open_positions = []
    trades = []
    rejected = []
    equity_curve = [{"timestamp": None, "equity": equity}]
    timeline = sorted(set(events) | {int(p["exit_timestamp"]) for p in open_positions})

    # Exit events are added dynamically, so iterate over the complete set of
    # candidate-entry timestamps and all next-candle exit timestamps.
    all_times = set(events)
    for rows in events.values():
        for candidate in rows:
            # The exit timestamp is the following available candle timestamp
            # for this symbol, resolved from its prepared series below.
            frame = prepared[candidate["symbol"]]
            match = frame.index[frame["timestamp"] == candidate["entry_ts"]] if "entry_ts" in candidate else []
            del match
    exits_by_time = {}
    for symbol, data in prepared.items():
        for i in range(1, len(data) - 1):
            ts = int(data.iloc[i]["timestamp"])
            if ts in events and any(c["symbol"] == symbol for c in events[ts]):
                exit_ts = int(data.iloc[i + 1]["timestamp"])
                exits_by_time.setdefault(exit_ts, []).append((symbol, i))
                all_times.add(exit_ts)

    active = {}
    for ts in sorted(all_times):
        # Realize positions whose planned exit candle is now available.
        for symbol, position in list(active.items()):
            if position["exit_timestamp"] != ts:
                continue
            row = position["exit_row"]
            stop = position["stop_loss_price"]
            exit_price = float(row["close"])
            reason = "candle_close"
            if float(row["low"]) <= stop:
                exit_price = min(float(row["open"]), stop)
                reason = "stop_loss"
            slipped_entry = position["entry"] * (1 + SLIPPAGE_RATE)
            slipped_exit = exit_price * (1 - SLIPPAGE_RATE)
            gross = position["quantity"] * (slipped_exit - slipped_entry)
            fees = position["quantity"] * (slipped_entry + slipped_exit) * FEE_RATE
            pnl = gross - fees
            before = equity
            equity += pnl
            trades.append({
                **{k: position[k] for k in ("symbol", "signal_timestamp", "entry_timestamp",
                   "entry_price", "quantity", "position_notional", "risk_budget",
                   "planned_stop_risk", "stop_loss_price")},
                "exit_timestamp": ts, "exit_price": exit_price, "exit_reason": reason,
                "fees_paid": fees, "pnl": pnl, "capital_before": before,
                "capital_after": equity,
            })
            del active[symbol]
            peak = max(peak, equity)
            max_drawdown = max(max_drawdown, (peak - equity) / peak * 100 if peak > 0 else 100)
            equity_curve.append({"timestamp": ts, "equity": equity})

        candidates = sorted(events.get(ts, []), key=lambda x: x["symbol"])
        candidate_positions = []
        candidate_meta = {}
        for candidate in candidates:
            symbol = candidate["symbol"]
            if symbol in active:
                rejected.append({"symbol": symbol, "timestamp": ts, "reasons": ["symbol_already_open"]})
                continue
            entry, atr = candidate["entry"], candidate["atr"]
            if not math.isfinite(atr) or atr <= 0:
                rejected.append({"symbol": symbol, "timestamp": ts, "reasons": ["invalid_atr"]})
                continue
            distance = atr * float(stop_loss_atr_multiple)
            if distance >= entry:
                rejected.append({"symbol": symbol, "timestamp": ts, "reasons": ["invalid_stop_distance"]})
                continue
            stop = entry - distance
            stop_exit = stop * (1 - SLIPPAGE_RATE)
            slipped_entry = entry * (1 + SLIPPAGE_RATE)
            loss_per_unit = slipped_entry - stop_exit + FEE_RATE * (slipped_entry + stop_exit)
            risk_budget = equity * float(risk_per_trade_percent) / 100
            notional = min(risk_budget * entry / loss_per_unit, equity * float(max_position_percent) / 100)
            qty = notional / entry
            risk = qty * loss_per_unit
            candidate_positions.append({"symbol": symbol, "position_notional": notional, "planned_stop_risk": risk})
            candidate_meta[symbol] = {**candidate, "stop": stop, "qty": qty, "notional": notional,
                                      "risk_budget": risk_budget, "risk": risk}

        if candidate_positions:
            gate = assess_portfolio_risk(
                candidate_positions,
                open_positions=[{"symbol": p["symbol"], "position_notional": p["position_notional"],
                                 "planned_stop_risk": p["planned_stop_risk"]} for p in active.values()],
                equity=equity,
                max_portfolio_risk_percent=max_portfolio_risk_percent,
                max_open_positions=max_open_positions,
                max_position_percent=max_position_percent,
            )
            for item in gate["rejected"]:
                rejected.append({"symbol": item["symbol"], "timestamp": ts, "reasons": item["reasons"]})
            accepted_symbols = {item["symbol"] for item in gate["accepted"]}
            for symbol in accepted_symbols:
                meta = candidate_meta[symbol]
                frame = prepared[symbol]
                idx = int(frame.index[frame["timestamp"] == ts][0])
                exit_row = frame.iloc[idx + 1]
                active[symbol] = {
                    "symbol": symbol, "signal_timestamp": meta["signal_ts"],
                    "entry_timestamp": ts, "entry": meta["entry"],
                    "position_notional": meta["notional"], "quantity": meta["qty"],
                    "risk_budget": meta["risk_budget"], "planned_stop_risk": meta["risk"],
                    "stop_loss_price": meta["stop"], "exit_timestamp": int(exit_row["timestamp"]),
                    "exit_row": exit_row,
                }

    # Flush any position whose exit timestamp was included in the timeline.
    for symbol, position in list(active.items()):
        row = position["exit_row"]
        exit_price = min(float(row["open"]), position["stop_loss_price"]) if float(row["low"]) <= position["stop_loss_price"] else float(row["close"])
        reason = "stop_loss" if float(row["low"]) <= position["stop_loss_price"] else "candle_close"
        se, sx = position["entry"] * (1 + SLIPPAGE_RATE), exit_price * (1 - SLIPPAGE_RATE)
        fees = position["quantity"] * (se + sx) * FEE_RATE
        pnl = position["quantity"] * (sx - se) - fees
        before = equity
        equity += pnl
        trades.append({**{k: position[k] for k in ("symbol", "signal_timestamp", "entry_timestamp",
            "entry_price", "quantity", "position_notional", "risk_budget", "planned_stop_risk", "stop_loss_price")},
            "exit_timestamp": position["exit_timestamp"], "exit_price": exit_price,
            "exit_reason": reason, "fees_paid": fees, "pnl": pnl,
            "capital_before": before, "capital_after": equity})
        peak = max(peak, equity)
        max_drawdown = max(max_drawdown, (peak - equity) / peak * 100 if peak > 0 else 100)
        equity_curve.append({"timestamp": position["exit_timestamp"], "equity": equity})

    trades.sort(key=lambda t: (t["entry_timestamp"], t["symbol"]))
    wins = sum(t["pnl"] > 0 for t in trades)
    return {
        "initial_capital": float(initial_capital), "final_capital": equity,
        "total_return_pct": (equity / float(initial_capital) - 1) * 100,
        "trades_count": len(trades), "win_rate_pct": wins / len(trades) * 100 if trades else 0.0,
        "max_drawdown_pct": max_drawdown, "max_portfolio_risk_percent": float(max_portfolio_risk_percent),
        "max_open_positions": max_open_positions, "max_position_percent": float(max_position_percent),
        "risk_per_trade_percent": float(risk_per_trade_percent),
        "peak_concurrent_positions": max((sum(1 for t in trades if t["entry_timestamp"] <= ts < t["exit_timestamp"])
            for ts in all_times), default=0),
        "equity_curve": equity_curve, "trades": trades, "rejected": rejected,
    }


run_portfolio_backtest = portfolio_backtest
