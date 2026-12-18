"""Optional numerical backends with explicit CPU fallback."""
import numpy as np


def detect_backend():
    try:
        import cupy
        count = int(cupy.cuda.runtime.getDeviceCount())
        if count > 0:
            return {"backend": "cupy", "available": True, "device_count": count}
    except Exception:
        pass
    try:
        import torch
        if torch.cuda.is_available():
            return {"backend": "torch", "available": True,
                    "device_count": int(torch.cuda.device_count())}
    except Exception:
        pass
    return {"backend": "numpy", "available": False, "device_count": 0}


def matrix_multiply(left, right, backend=None):
    """Execute a finite 2-D matrix product on CUDA when available, else NumPy."""
    a = np.asarray(left)
    b = np.asarray(right)
    if a.ndim != 2 or b.ndim != 2:
        raise ValueError("matrix inputs must be two-dimensional")
    if a.shape[1] != b.shape[0]:
        raise ValueError("matrix dimensions are not aligned")
    if a.dtype.kind not in "iuf" or b.dtype.kind not in "iuf":
        raise TypeError("matrix inputs must be real numeric arrays")
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    if not np.isfinite(a).all() or not np.isfinite(b).all():
        raise ValueError("matrix inputs must be finite")
    selected = backend or detect_backend()
    name = selected.get("backend", "numpy")
    if selected.get("available") and name == "cupy":
        import cupy
        result = cupy.asnumpy(cupy.asarray(a) @ cupy.asarray(b))
        return result, {"backend": "cupy", "accelerated": True}
    if selected.get("available") and name == "torch":
        import torch
        device = torch.device("cuda")
        ta = torch.as_tensor(a, device=device)
        tb = torch.as_tensor(b, device=device)
        result = (ta @ tb).detach().cpu().numpy()
        return result, {"backend": "torch", "accelerated": True}
    return np.matmul(a, b), {"backend": "numpy", "accelerated": False}
