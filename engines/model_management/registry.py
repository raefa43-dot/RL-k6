"""Atomic, metadata-validated registry for trusted model artifacts."""
import json, hashlib, os, tempfile
from pathlib import Path

class ModelRegistry:
    def __init__(self, root="storage/model_registry"):
        self.root=Path(root)
    def register(self, name, artifact_path, metadata):
        if not isinstance(name,str) or not name or "/" in name or "\\" in name: raise ValueError("invalid model name")
        source=Path(artifact_path)
        if not source.is_file(): raise FileNotFoundError(source)
        if not isinstance(metadata,dict) or not metadata: raise ValueError("metadata must be a non-empty object")
        digest=hashlib.sha256(source.read_bytes()).hexdigest()
        self.root.mkdir(parents=True,exist_ok=True)
        target=self.root/f"{name}-{digest[:12]}.pkl"
        if not target.exists():
            fd,tmp=tempfile.mkstemp(dir=self.root,prefix=".model-")
            try:
                with os.fdopen(fd,"wb") as out: out.write(source.read_bytes()); out.flush(); os.fsync(out.fileno())
                os.replace(tmp,target)
            except Exception:
                if os.path.exists(tmp): os.unlink(tmp)
                raise
        record={"name":name,"artifact":target.name,"sha256":digest,"metadata":metadata}
        index=self.root/"registry.json"
        records=json.loads(index.read_text("utf-8")) if index.exists() else {}
        records[name]=record
        fd,tmp=tempfile.mkstemp(dir=self.root,prefix=".registry-")
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as out: json.dump(records,out,ensure_ascii=False,allow_nan=False,indent=2); out.flush(); os.fsync(out.fileno())
            os.replace(tmp,index)
        except Exception:
            if os.path.exists(tmp): os.unlink(tmp)
            raise
        return record
    def get(self,name):
        index=self.root/"registry.json"
        if not index.is_file(): raise KeyError(name)
        record=json.loads(index.read_text("utf-8")).get(name)
        if record is None: raise KeyError(name)
        path=self.root/record["artifact"]
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=record["sha256"]: raise ValueError("model artifact integrity check failed")
        return {**record,"path":path}
    def list(self):
        index=self.root/"registry.json"
        return list(json.loads(index.read_text("utf-8")).values()) if index.exists() else []
