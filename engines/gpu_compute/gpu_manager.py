"""Select an available compute backend without making acceleration mandatory."""
from .backend import detect_backend
class GPUManager:
 def __init__(self): self.capability=detect_backend()
 @property
 def backend(self): return self.capability["backend"]
 @property
 def accelerated(self): return bool(self.capability["available"])
 def map_batches(self,items,batch_size,processor,cpu_processor=None):
  if not callable(processor): raise TypeError("processor must be callable")
  fn=processor if self.accelerated else (cpu_processor or processor)
  if not callable(fn): raise TypeError("CPU processor must be callable")
  from .batching import iter_batches
  return [fn(batch) for batch in iter_batches(items,batch_size)]
