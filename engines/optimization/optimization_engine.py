"""Walk-forward evaluator orchestration with non-overlapping chronological partitions."""
import math
from .walk_forward import walk_forward_splits
def evaluate_walk_forward(data,evaluator,train_size,validation_size,test_size,step_size=None):
 if not callable(evaluator): raise TypeError("evaluator must be callable")
 windows=walk_forward_splits(len(data),train_size,validation_size,test_size,step_size)
 results=[]
 for number,window in enumerate(windows):
  a,b=window["train"]; c,d=window["validation"]; e,f=window["test"]
  result=evaluator(data[a:b],data[c:d],data[e:f])
  if not isinstance(result,dict) or isinstance(result.get("score"),bool) or not isinstance(result.get("score"),(int,float)) or not math.isfinite(result["score"]): raise ValueError("evaluator must return a finite numeric score")
  results.append({"window":number,**window,"metrics":result})
 return {"windows":results,"mean_score":sum(row["metrics"]["score"] for row in results)/len(results),"evaluation":"chronological_walk_forward"}
