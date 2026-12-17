"""Safe optional accelerator detection; CUDA libraries are never mandatory."""
def detect_backend():
 try:
  import cupy
  count=int(cupy.cuda.runtime.getDeviceCount())
  if count>0: return {"backend":"cupy","available":True,"device_count":count}
 except Exception: pass
 try:
  import torch
  if torch.cuda.is_available(): return {"backend":"torch","available":True,"device_count":torch.cuda.device_count()}
 except Exception: pass
 return {"backend":"numpy","available":False,"device_count":0}
