"""Manage optional GPU execution and deterministic CPU fallback."""
from .backend import detect_backend, matrix_multiply


class GPUManager:
    def __init__(self, capability=None):
        self.capability = capability or detect_backend()

    @property
    def backend(self):
        return self.capability["backend"]

    @property
    def accelerated(self):
        return bool(self.capability["available"])

    def multiply(self, left, right):
        """Run a real matrix multiplication and report the backend actually used."""
        return matrix_multiply(left, right, backend=self.capability)

    def map_batches(self, items, batch_size, processor, cpu_processor=None):
        if not callable(processor):
            raise TypeError("processor must be callable")
        fn = processor if self.accelerated else (cpu_processor or processor)
        if not callable(fn):
            raise TypeError("CPU processor must be callable")
        from .batching import iter_batches
        return [fn(batch) for batch in iter_batches(items, batch_size)]
