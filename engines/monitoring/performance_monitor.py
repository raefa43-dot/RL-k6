"""Validate and summarize equity-curve performance for simulation reports."""
from engines.risk_portfolio.drawdown import assess_drawdown
def summarize_equity(equity_curve,max_drawdown_pct=20.0):
 values=list(equity_curve)
 if len(values)<2: raise ValueError("at least two equity observations are required")
 drawdown=assess_drawdown(values,max_drawdown_pct)
 start,end=float(values[0]),float(values[-1])
 returns=[float(b)/float(a)-1 for a,b in zip(values[:-1],values[1:])]
 return {"initial_equity":start,"final_equity":end,"total_return_pct":(end/start-1)*100,"max_drawdown_pct":drawdown["max_drawdown_pct"],"drawdown_limit_breached":drawdown["breached"],"observations":len(values),"periods":len(returns),"live_trading":False}
