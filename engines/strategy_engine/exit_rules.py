"""Risk-aware exit conditions as a pure, vectorized research function."""

import math
import numpy as np
import pandas as pd


def evaluate_exit_rules(frame, stop_loss_pct=None, take_profit_pct=None, max_holding_bars=None):
    required = {"entry_price", "close", "holding_bars"}
    if not isinstance(frame, pd.DataFrame) or not required.issubset(frame.columns) or frame.empty:
        raise ValueError("frame requires entry_price, close and holding_bars")

    for name, value in (("stop_loss_pct", stop_loss_pct), ("take_profit_pct", take_profit_pct)):
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or value <= 0
        ):
            raise ValueError(f"{name} must be finite and positive")
    if max_holding_bars is not None and (
        isinstance(max_holding_bars, bool) or not isinstance(max_holding_bars, int)
        or max_holding_bars < 1
    ):
        raise ValueError("max_holding_bars must be a positive integer")

    entry = pd.to_numeric(frame["entry_price"], errors="coerce")
    close = pd.to_numeric(frame["close"], errors="coerce")
    if (entry.isna().any() or close.isna().any()
            or not np.isfinite(entry.to_numpy(dtype=float)).all()
            or not np.isfinite(close.to_numpy(dtype=float)).all()
            or (entry <= 0).any() or (close <= 0).any()):
        raise ValueError("prices must be finite and positive")

    change = close / entry - 1.0
    if not np.isfinite(change.to_numpy(dtype=float)).all():
        raise ValueError("price returns must be finite")

    exit_now = pd.Series(False, index=frame.index)
    if stop_loss_pct is not None:
        exit_now |= change.le(-stop_loss_pct / 100.0)
    if take_profit_pct is not None:
        exit_now |= change.ge(take_profit_pct / 100.0)
    if max_holding_bars is not None:
        holding = pd.to_numeric(frame["holding_bars"], errors="coerce")
        if (holding.isna().any() or not np.isfinite(holding.to_numpy(dtype=float)).all()
                or (holding < 0).any() or (holding % 1 != 0).any()):
            raise ValueError("holding_bars must contain finite non-negative integers")
        exit_now |= holding.ge(max_holding_bars)
    return exit_now.rename("exit_signal")
