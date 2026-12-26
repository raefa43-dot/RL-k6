"""Shared-equity, multi-symbol, multi-candle Spot backtester (research only)."""
import math
import pandas as pd

from config.risk_config import (
    FEE_RATE, INITIAL_CAPITAL, MAX_OPEN_POSITIONS, MAX_PORTFOLIO_RISK_PERCENT,
    MAX_POSITION_PERCENT, RISK_PER_TRADE_PERCENT, SLIPPAGE_RATE,
)
from data.candle_time import filter_closed_candles
from engines.portfolio_risk import assess_portfolio_risk


def portfolio_backtest(
    market_data, timeframe, initial_capital=INITIAL_CAPITAL, now_ms=None,
    signal_column="market_signal", risk_per_trade_percent=RISK_PER_TRADE_PERCENT,
    stop_loss_atr_multiple=2.0,
    max_portfolio_risk_percent=MAX_PORTFOLIO_RISK_PERCENT,
    max_open_positions=MAX_OPEN_POSITIONS,
    max_position_percent=MAX_POSITION_PERCENT,
):
    """Simulate concurrent long Spot positions over a shared, timestamped portfolio.

    Signals are read only from closed candles and acted on at the next candle open.
    Longs remain open across candles until an ATR stop, a bearish closed-candle
    signal (executed at the following open), or end-of-data liquidation.
    """
    if not isinstance(market_data, dict) or not market_data:
        raise ValueError("market_data must be a non-empty mapping")
    numeric = (initial_capital, risk_per_trade_percent, stop_loss_atr_multiple,
               max_portfolio_risk_percent, max_position_percent)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in numeric):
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

    frames, timeline = {}, set()
    for raw_symbol, raw in market_data.items():
        if not isinstance(raw_symbol, str) or not raw_symbol.strip():
            raise ValueError("Symbols must be non-empty strings")
        symbol = raw_symbol.strip().upper()
        if symbol in frames:
            raise ValueError("Duplicate normalized symbols are not allowed")
        frame = filter_closed_candles(raw, timeframe, now_ms=now_ms).copy()
        required = {"timestamp", "open", "high", "low", "close", "atr_14", signal_column}
        missing = required - set(frame.columns)
        if missing:
            raise ValueError(f"{symbol} missing columns: {sorted(missing)}")
        frame = frame.sort_values("timestamp", kind="stable").reset_index(drop=True)
        if frame.empty:
            raise ValueError(f"{symbol} has no closed candles")
        ts = pd.to_numeric(frame["timestamp"], errors="coerce")
        if ts.isna().any() or not ts.map(math.isfinite).all() or ts.duplicated().any() or (ts.diff().dropna() <= 0).any():
            raise ValueError(f"{symbol} timestamps must be valid and strictly increasing")
        for col in ("open", "high", "low", "close"):
            frame[col] = pd.to_numeric(frame[col], errors="coerce")
        prices = frame[["open", "high", "low", "close"]]
        if prices.isna().any().any() or not prices.map(math.isfinite).all().all() or (prices <= 0).any().any():
            raise ValueError(f"{symbol} has invalid OHLC prices")
        if ((frame.high < frame[["open", "close"]].max(axis=1)) |
            (frame.low > frame[["open", "close"]].min(axis=1)) |
            (frame.high < frame.low)).any():
            raise ValueError(f"{symbol} has invalid OHLC range")
        frames[symbol] = frame
        timeline.update(int(x) for x in frame.timestamp)

    # Timestamp -> candle row. Rows are already closed; no future row is consulted.
    rows = {
        symbol: {int(row.timestamp): row for row in frame.itertuples(index=False)}
        for symbol, frame in frames.items()
    }
    positions, trades, rejected = {}, [], []
    cash_equity = float(initial_capital)
    peak_equity, max_drawdown = cash_equity, 0.0
    curve = [{"timestamp": None, "equity": cash_equity}]
    peak_concurrent = 0
    last_marks = {}

    def marked_equity(exclude_symbol=None):
        # Spot equity = available cash + liquidation value of owned assets.
        value = cash_equity
        for symbol, position in positions.items():
            if symbol == exclude_symbol:
                continue
            mark = last_marks.get(symbol, position["entry"])
            exit_fill = mark * (1 - SLIPPAGE_RATE)
            value += position["qty"] * exit_fill * (1 - FEE_RATE)
        return value

    def update_drawdown(timestamp):
        nonlocal peak_equity, max_drawdown
        equity = marked_equity()
        peak_equity = max(peak_equity, equity)
        drawdown = (peak_equity - equity) / peak_equity * 100 if peak_equity > 0 else 100
        max_drawdown = max(max_drawdown, drawdown)
        curve.append({"timestamp": timestamp, "equity": equity})
        return equity

    def close_position(symbol, position, raw_exit, timestamp, reason):
        nonlocal cash_equity, peak_equity, max_drawdown
        entry_fill = position["entry"] * (1 + SLIPPAGE_RATE)
        exit_fill = raw_exit * (1 - SLIPPAGE_RATE)
        entry_fee = position["qty"] * entry_fill * FEE_RATE
        exit_fee = position["qty"] * exit_fill * FEE_RATE
        fees = entry_fee + exit_fee
        entry_cost = position["qty"] * entry_fill + entry_fee
        exit_proceeds = position["qty"] * exit_fill - exit_fee
        pnl = exit_proceeds - entry_cost
        before = marked_equity()
        cash_equity += exit_proceeds
        trade = {
            "symbol": symbol, "signal_timestamp": position["signal_timestamp"],
            "entry_timestamp": position["entry_timestamp"], "exit_timestamp": timestamp,
            "holding_candles": position["holding_candles"],
            "entry_price": position["entry"], "exit_price": raw_exit,
            "exit_reason": reason, "quantity": position["qty"],
            "position_notional": position["notional"], "risk_budget": position["budget"],
            "planned_stop_risk": position["risk"], "stop_loss_price": position["stop"],
            "fees_paid": fees, "pnl": pnl, "return_pct": pnl / position["notional"] * 100,
            "entry_cost": entry_cost, "exit_proceeds": exit_proceeds,
            "capital_before": before,
            "capital_after": marked_equity(exclude_symbol=symbol),
        }
        trades.append(trade)
        last_marks[symbol] = raw_exit

    for timestamp in sorted(timeline):
        current_rows = {s: rows[s][timestamp] for s in rows if timestamp in rows[s]}

        # Keep last_marks at the prior as-of point while sizing and admitting entries.
        # Current-candle closes are not available at this candle's open and must not
        # influence entry sizing or portfolio-risk decisions.
        # Resolve exits of positions carried into this candle before admitting new entries.
        for symbol in sorted(list(positions)):
            row = current_rows.get(symbol)
            if row is None:
                continue
            pos = positions[symbol]
            open_price, low = float(row.open), float(row.low)
            if open_price <= pos["stop"]:
                close_position(symbol, pos, open_price, timestamp, "stop_loss_gap")
                del positions[symbol]
            elif low <= pos["stop"]:
                close_position(symbol, pos, pos["stop"], timestamp, "stop_loss")
                del positions[symbol]
            elif pos["exit_signal"]:
                close_position(symbol, pos, open_price, timestamp, "bearish_signal")
                del positions[symbol]
            else:
                pos["holding_candles"] += 1
                pos["exit_signal"] = row.market_signal == "BEARISH"

        # Candidates use only the immediately preceding closed candle's signal and ATR.
        candidates, meta = [], {}
        for symbol in sorted(current_rows):
            frame = frames[symbol]
            idx = frame.index[frame["timestamp"].astype("int64") == timestamp]
            if len(idx) == 0:
                continue
            i = int(idx[0])
            if i == 0 or symbol in positions:
                continue
            previous = frame.iloc[i - 1]
            row = current_rows[symbol]
            if previous[signal_column] != "BULLISH":
                continue
            entry = float(row.open)
            atr = float(previous.atr_14) if pd.notna(previous.atr_14) else float("nan")
            if not math.isfinite(atr) or atr <= 0 or atr * stop_loss_atr_multiple >= entry:
                rejected.append({"symbol": symbol, "timestamp": timestamp, "reasons": ["invalid_atr_or_stop"]})
                continue
            stop = entry - atr * stop_loss_atr_multiple
            entry_fill = entry * (1 + SLIPPAGE_RATE)
            stop_fill = stop * (1 - SLIPPAGE_RATE)
            loss_unit = entry_fill - stop_fill + FEE_RATE * (entry_fill + stop_fill)
            sizing_equity = max(0.0, marked_equity())
            if sizing_equity <= 0:
                rejected.append({"symbol": symbol, "timestamp": timestamp, "reasons": ["non_positive_equity"]})
                continue
            budget = sizing_equity * risk_per_trade_percent / 100
            notional = min(budget * entry / loss_unit, sizing_equity * max_position_percent / 100)
            qty = notional / entry
            risk = qty * loss_unit
            candidates.append({"symbol": symbol, "position_notional": notional, "planned_stop_risk": risk})
            meta[symbol] = {
                "entry": entry, "stop": stop, "qty": qty, "notional": notional,
                "budget": budget, "risk": risk, "signal_timestamp": int(previous.timestamp),
                "entry_timestamp": timestamp, "holding_candles": 1, "exit_signal": row.market_signal == "BEARISH",
                "entry_fill": entry_fill,
                "entry_cost": qty * entry_fill * (1 + FEE_RATE),
            }

        if candidates:
            existing = [
                {"symbol": s, "position_notional": p["notional"], "planned_stop_risk": p["risk"]}
                for s, p in positions.items()
            ]
            gate = assess_portfolio_risk(
                candidates, open_positions=existing, equity=max(marked_equity(), 1e-12),
                max_portfolio_risk_percent=max_portfolio_risk_percent,
                max_open_positions=max_open_positions,
                max_position_percent=max_position_percent,
            )
            rejected.extend({"symbol": x["symbol"], "timestamp": timestamp, "reasons": x["reasons"]} for x in gate["rejected"])
            for item in gate["accepted"]:
                symbol = item["symbol"]
                pos = meta[symbol]
                # Spot purchases must be fully funded from available quote cash.
                if pos["entry_cost"] > cash_equity + 1e-12:
                    rejected.append({
                        "symbol": symbol, "timestamp": timestamp,
                        "reasons": ["insufficient_available_cash"],
                    })
                    continue
                cash_equity -= pos["entry_cost"]
                positions[symbol] = pos
                row = current_rows[symbol]
                # Entry is at this candle open; a stop touched later in this candle is valid.
                if float(row.low) <= pos["stop"]:
                    raw_exit = min(float(row.open), pos["stop"])
                    close_position(symbol, pos, raw_exit, timestamp, "stop_loss")
                    del positions[symbol]

        # The current candle is now fully processed. Publish its closes only for
        # end-of-candle mark-to-market and the next timestamp's decisions.
        for symbol, row in current_rows.items():
            last_marks[symbol] = float(row.close)

        peak_concurrent = max(peak_concurrent, len(positions))
        update_drawdown(timestamp)

    # Liquidate remaining positions at each symbol's final available close.
    for symbol in sorted(list(positions)):
        frame = frames[symbol]
        last = frame.iloc[-1]
        close_position(symbol, positions[symbol], float(last.close), int(last.timestamp), "end_of_data")
        del positions[symbol]
        update_drawdown(int(last.timestamp))

    wins = sum(t["pnl"] > 0 for t in trades)
    return {
        "initial_capital": float(initial_capital), "final_capital": cash_equity,
        "final_equity": marked_equity(),
        "total_return_pct": (cash_equity / initial_capital - 1) * 100,
        "trades_count": len(trades), "win_rate_pct": wins / len(trades) * 100 if trades else 0.0,
        "max_drawdown_pct": max_drawdown, "risk_per_trade_percent": float(risk_per_trade_percent),
        "max_portfolio_risk_percent": float(max_portfolio_risk_percent),
        "max_open_positions": max_open_positions, "max_position_percent": float(max_position_percent),
        "peak_concurrent_positions": peak_concurrent, "open_positions_at_end": len(positions),
        "equity_curve": curve, "trades": sorted(trades, key=lambda t: (t["entry_timestamp"], t["symbol"])),
        "rejected": rejected,
    }


run_portfolio_backtest = portfolio_backtest
