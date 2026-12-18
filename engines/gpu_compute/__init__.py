"""Optional GPU numerical execution with CPU fallback."""
from .backend import detect_backend, matrix_multiply
from .gpu_manager import GPUManager

__all__ = ["detect_backend", "matrix_multiply", "GPUManager"]
