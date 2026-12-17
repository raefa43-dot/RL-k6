"""Central pre-trade risk gate. Returns decisions only; never submits orders."""
from .position_sizing import calculate_position_size
from .exposure import calculate_exposure
from .drawdown import assess_drawdown
class RiskManager:
    def __init__(self,max_risk_fraction=0.005,max_gross_exposure_fraction=1.0,max_drawdown_pct=20.0):
        if not 0<max_risk_fraction<=1 or not 0<max_gross_exposure_fraction<=10 or not 0<max_drawdown_pct<=100: raise ValueError("invalid risk limits")
        self.max_risk_fraction=max_risk_fraction; self.max_gross_exposure_fraction=max_gross_exposure_fraction; self.max_drawdown_pct=max_drawdown_pct
    def evaluate(self,equity,entry_price,stop_price,positions,mark_prices,equity_curve):
        if equity<=0: raise ValueError("equity must be positive")
        sizing=calculate_position_size(equity,entry_price,stop_price,self.max_risk_fraction)
        exposure=calculate_exposure(positions,mark_prices)
        drawdown=assess_drawdown(equity_curve,self.max_drawdown_pct)
        projected=(exposure["gross_exposure"]+sizing["notional"])/equity
        reasons=[]
        if projected>self.max_gross_exposure_fraction: reasons.append("GROSS_EXPOSURE_LIMIT")
        if drawdown["breached"]: reasons.append("DRAWDOWN_LIMIT")
        return {"approved":not reasons,"reasons":reasons,"sizing":sizing,"exposure":exposure,"projected_gross_exposure_fraction":projected,"drawdown":drawdown,"live_orders":False}
