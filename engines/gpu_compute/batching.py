"""Memory-bounded chunk iterator for sequence workloads."""
def iter_batches(items,batch_size):
 if isinstance(batch_size,bool) or not isinstance(batch_size,int) or batch_size<1: raise ValueError("batch_size must be positive integer")
 for start in range(0,len(items),batch_size): yield items[start:start+batch_size]
