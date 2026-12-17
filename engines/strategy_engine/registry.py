"""Explicit strategy registration; no implicit activation."""
class StrategyRegistry:
    def __init__(self): self._strategies={}
    def register(self,name,strategy):
        if not isinstance(name,str) or not name or name in self._strategies: raise ValueError("strategy name must be unique and non-empty")
        if not callable(strategy): raise TypeError("strategy must be callable")
        self._strategies[name]=strategy
    def get(self,name):
        if name not in self._strategies: raise KeyError(name)
        return self._strategies[name]
    def names(self): return sorted(self._strategies)
    def evaluate(self,name,frame):
        result=self.get(name)(frame.copy())
        if len(result)!=len(frame): raise ValueError("strategy output must align with input rows")
        return result
