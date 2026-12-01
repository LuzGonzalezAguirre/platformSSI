"""Read/write diagnostics restricted to server-configured storage roots."""
import os
import tempfile
from pathlib import Path

def resolve_root(value):
    if not value:
        raise ValueError("Storage is not configured")
    root = Path(value).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Storage root is not a directory")
    return root

def probe(value):
    result = {"configured": bool(value), "readable": False, "writable": False, "status": "unconfigured"}
    if not value:
        return result
    try:
        root = resolve_root(value)
        with os.scandir(root) as entries:
            next(entries, None)
        result["readable"] = True
        result["status"] = "write_failed"
        with tempfile.TemporaryFile(dir=root) as stream:
            stream.write(b"tooling-storage-check")
            stream.flush()
            stream.seek(0)
            if stream.read() != b"tooling-storage-check":
                raise OSError("Readback failed")
        result["writable"] = True
        result["status"] = "ok"
    except (OSError, ValueError, RuntimeError):
        if not result["readable"]:
            result["status"] = "inaccessible"
    return result
