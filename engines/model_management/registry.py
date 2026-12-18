"""Atomic model artifact registry with path, metadata and integrity validation."""
import hashlib
import json
import math
import os
import tempfile
from pathlib import Path

class ModelRegistry:
    def __init__(self, root="storage/model_registry"):
        self.root = Path(root)

    @staticmethod
    def _validate_name(name):
        if not isinstance(name, str) or not name or name in {".", ".."} or any(ch in name for ch in ("/", "\\", "\\0")):
            raise ValueError("invalid model name")

    @staticmethod
    def _validate_metadata(metadata):
        if not isinstance(metadata, dict) or not metadata:
            raise ValueError("metadata must be a non-empty object")
        try:
            json.dumps(metadata, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("metadata must be finite JSON-serializable data") from exc

    def _read_index(self):
        index = self.root / "registry.json"
        if not index.exists():
            return {}
        records = json.loads(index.read_text("utf-8"))
        if not isinstance(records, dict):
            raise ValueError("registry index must contain an object")
        return records

    def register(self, name, artifact_path, metadata):
        self._validate_name(name)
        self._validate_metadata(metadata)
        source = Path(artifact_path)
        if not source.is_file():
            raise FileNotFoundError(source)
        payload = source.read_bytes()
        digest = hashlib.sha256(payload).hexdigest()
        self.root.mkdir(parents=True, exist_ok=True)
        target = self.root / f"{name}-{digest[:12]}.pkl"
        if not target.exists():
            fd, temporary = tempfile.mkstemp(dir=self.root, prefix=".model-")
            try:
                with os.fdopen(fd, "wb") as output:
                    output.write(payload)
                    output.flush()
                    os.fsync(output.fileno())
                os.replace(temporary, target)
            except Exception:
                if os.path.exists(temporary):
                    os.unlink(temporary)
                raise
        records = self._read_index()
        records[name] = {"name": name, "artifact": target.name, "sha256": digest, "metadata": metadata}
        fd, temporary = tempfile.mkstemp(dir=self.root, prefix=".registry-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as output:
                json.dump(records, output, ensure_ascii=False, allow_nan=False, indent=2)
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary, self.root / "registry.json")
        except Exception:
            if os.path.exists(temporary):
                os.unlink(temporary)
            raise
        return records[name].copy()

    def get(self, name):
        self._validate_name(name)
        record = self._read_index().get(name)
        if not isinstance(record, dict):
            raise KeyError(name)
        artifact = record.get("artifact")
        digest = record.get("sha256")
        if not isinstance(artifact, str) or Path(artifact).name != artifact or not isinstance(digest, str):
            raise ValueError("invalid registry artifact reference")
        path = self.root / artifact
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("model artifact integrity check failed")
        return {**record, "path": path}

    def list(self):
        records = self._read_index()
        return [records[key].copy() for key in sorted(records) if isinstance(records[key], dict)]
