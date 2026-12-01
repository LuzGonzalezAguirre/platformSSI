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


import ntpath
import re
import shutil
from contextlib import contextmanager

RESERVED = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
MARKER = ".tooling-incomplete"

def root_key(value):
    return ntpath.normcase(ntpath.normpath(value))

def checked_root(configured, requested):
    if not configured or root_key(configured) != root_key(requested):
        raise ValueError("Root not permitted")
    return resolve_root(configured)

def relative_parts(value):
    if not value or len(value) > 1000 or "\\" in value:
        raise ValueError("Invalid path")
    parts = value.split("/")
    for part in parts:
        if (not part or part.casefold() in {".", "..", MARKER} or part.endswith((" ", ".")) or
                re.search(r'[<>:"|?*\x00-\x1f]', part) or
                part.split(".")[0].upper() in RESERVED):
            raise ValueError("Invalid path")
    return parts

def safe_path(root, relative):
    root = root.resolve(strict=True)
    path = root
    for part in relative_parts(relative):
        path = path / part
        if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
            raise ValueError("Linked paths are not permitted")
        # Windows Python 3.11: reject all reparse points, including junctions.
        if path.exists() and getattr(path.lstat(), "st_file_attributes", 0) & 0x400:
            raise ValueError("Reparse points are not permitted")
    if not path.resolve().is_relative_to(root):
        raise ValueError("Outside root")
    return path

def checked_operation(operation):
    if not re.fullmatch(r"[0-9a-f]{32}", operation or ""):
        raise ValueError("Invalid operation")
    return operation

def begin_revision(root, relative, operation):
    checked_operation(operation)
    if len(relative_parts(relative)) != 2:
        raise ValueError("Expected fixture/revision")
    target = safe_path(root, relative)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.mkdir(exist_ok=False)
    try:
        (target / MARKER).write_text(operation, encoding="ascii")
    except Exception:
        target.rmdir()
        raise

def owned_revision(root, relative, operation):
    checked_operation(operation)
    if len(relative_parts(relative)) != 2:
        raise ValueError("Expected fixture/revision")
    target = safe_path(root, relative)
    marker = target / MARKER
    if marker.is_symlink() or getattr(marker.lstat(), "st_file_attributes", 0) & 0x400:
        raise ValueError("Invalid revision marker")
    if marker.read_text(encoding="ascii") != operation:
        raise ValueError("Operation does not own revision")
    return target

def finish_revision(root, relative, operation, abort=False):
    target = owned_revision(root, relative, operation)
    if abort:
        shutil.rmtree(target)
    else:
        (target / MARKER).unlink()

@contextmanager
def exclusive_upload(target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as stream:
        try:
            yield stream
        except BaseException:
            stream.close()
            target.unlink(missing_ok=True)
            raise


def valid_image_path(parts):
    return len(parts) == 2 and re.fullmatch(r"[0-9a-f]{32}\.(jpg|png|webp|gif)", parts[-1]) is not None
