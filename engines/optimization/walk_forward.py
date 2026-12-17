"""Chronological walk-forward partitions; no shuffling or future leakage."""
def walk_forward_splits(n_rows,train_size,validation_size,test_size,step_size=None):
 vals=(n_rows,train_size,validation_size,test_size)
 if any(isinstance(x,bool) or not isinstance(x,int) or x<1 for x in vals): raise ValueError("all sizes must be positive integers")
 step_size=test_size if step_size is None else step_size
 if isinstance(step_size,bool) or not isinstance(step_size,int) or step_size<1: raise ValueError("step_size must be positive")
 result=[]; start=0
 while start+train_size+validation_size+test_size<=n_rows:
  a=start+train_size; b=a+validation_size; c=b+test_size
  result.append({"train":(start,a),"validation":(a,b),"test":(b,c)}); start+=step_size
 if not result: raise ValueError("insufficient rows for one walk-forward split")
 return result
