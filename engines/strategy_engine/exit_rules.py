"""Risk-aware exit conditions as a pure, vectorized research function."""
import pandas as pd
def evaluate_exit_rules(frame, stop_loss_pct=None, take_profit_pct=None, max_holding_bars=None):
    if not isinstance(frame,pd.DataFrame) or not {"entry_price","close","holding_bars"}.issubset(frame.columns): raise ValueError("frame requires entry_price, close and holding_bars")
    for name,value in (("stop_loss_pct",stop_loss_pct),("take_profit_pct",take_profit_pct)):
        if value is not None and (isinstance(value,bool) or not isinstance(value,(int,float)) or value<=0): raise ValueError(f"{name} must be positive")
    if max_holding_bars is not None and (isinstance(max_holding_bars,bool) or not isinstance(max_holding_bars,int) or max_holding_bars<1): raise ValueError("max_holding_bars must be positive")
    entry=pd.to_numeric(frame.entry_price,errors="coerce"); close=pd.to_numeric(frame.close,errors="coerce")
    if entry.isna().any() or close.isna().any() or (entry<=0).any() or (close<=0).any(): raise ValueError("prices must be finite and positive")
    change=close/entry-1
    exit_now=pd.Series(False,index=frame.index)
    if stop_loss_pct is not None: exit_now|=change.le(-stop_loss_pct/100)
    if take_profit_pct is not None: exit_now|=change.ge(take_profit_pct/100)
    if max_holding_bars is not None: exit_now|=pd.to_numeric(frame.holding_bars,errors="coerce").ge(max_holding_bars)
    return exit_now.rename("exit_signal")
