"""Research portfolio state and rebalance sizing; deliberately no order routing."""
from .exposure import calculate_exposure
from .position_sizing import calculate_position_size
class PortfolioManager:
 def __init__(self,equity,max_positions=5,max_symbol_fraction=.25):
  if isinstance(equity,bool) or not isinstance(equity,(int,float)) or equity<=0: raise ValueError("equity must be positive")
  if isinstance(max_positions,bool) or not isinstance(max_positions,int) or max_positions<1: raise ValueError("max_positions must be positive")
  if not 0<max_symbol_fraction<=1: raise ValueError("max_symbol_fraction must be in (0,1]")
  self.equity=float(equity); self.max_positions=max_positions; self.max_symbol_fraction=max_symbol_fraction; self.positions={}
 def set_position(self,symbol,quantity):
  if not isinstance(symbol,str) or not symbol or isinstance(quantity,bool) or not isinstance(quantity,(int,float)): raise ValueError("invalid position")
  if not __import__("math").isfinite(quantity): raise ValueError("quantity must be finite")
  if quantity==0: self.positions.pop(symbol,None)
  else:
   if symbol not in self.positions and len(self.positions)>=self.max_positions: raise ValueError("maximum open positions reached")
   self.positions[symbol]=float(quantity)
 def snapshot(self,mark_prices):
  positions=[{"symbol":s,"quantity":q} for s,q in self.positions.items()]
  exposure=calculate_exposure(positions,mark_prices)
  return {"equity":self.equity,"positions":positions,"exposure":exposure,"live_orders":False}
 def target_quantity(self,symbol,entry_price,stop_price,risk_fraction):
  sizing=calculate_position_size(self.equity,entry_price,stop_price,risk_fraction,max_notional=self.equity*self.max_symbol_fraction)
  return {"symbol":symbol,**sizing,"live_orders":False}
