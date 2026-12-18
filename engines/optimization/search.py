"""Bounded parameter search using a caller-supplied evaluator."""
import math
from engines.strategy_engine.optimizer import parameter_grid
def evaluate_parameter_grid(space,evaluator,max_combinations=500,maximize=True):
 if not callable(evaluator): raise TypeError("evaluator must be callable")
 rows=[]
 for params in parameter_grid(space,max_combinations):
  metrics=evaluator(dict(params))
  if not isinstance(metrics,dict): raise ValueError("evaluator must return a metrics mapping")
  score=metrics.get("score")
  if isinstance(score,bool) or not isinstance(score,(int,float)) or not math.isfinite(score): raise ValueError("evaluator score must be finite")
  rows.append({"parameters":params,"score":float(score),"metrics":metrics})
 if not rows: raise ValueError("no candidates evaluated")
 rows.sort(key=lambda row:row["score"],reverse=maximize)
 return {"best":rows[0],"results":rows}
