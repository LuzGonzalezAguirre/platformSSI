"""Private Windows storage gateway. Only configured roots are accessible."""
import os
import hashlib
import re
import secrets
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from storage import (probe, checked_root, safe_path, begin_revision, finish_revision,
                     owned_revision, exclusive_upload, relative_parts)

load_dotenv(Path(__file__).with_name(".env"))
TOKEN = os.environ.get("TOOLING_PROXY_TOKEN", "")
if len(TOKEN) < 32:
    raise RuntimeError("TOOLING_PROXY_TOKEN must contain at least 32 characters.")
ROOTS = {
    "design": os.environ.get("TOOLING_DESIGN_ROOT", ""),
    "images": os.environ.get("TOOLING_IMAGE_ROOT", ""),
}
if not all(ROOTS.values()):
    raise RuntimeError("Both storage roots must be configured.")

app = FastAPI(title="Tooling Storage Proxy", docs_url=None, redoc_url=None, openapi_url=None)
bearer = HTTPBearer(auto_error=False)

def verify(credentials: HTTPAuthorizationCredentials = Depends(bearer)):
    if credentials is None or not secrets.compare_digest(credentials.credentials, TOKEN):
        raise HTTPException(status_code=401, detail="Unauthorized")

@app.get("/health", dependencies=[Depends(verify)])
def health():
    return {"status": "ok"}

@app.get("/storage/diagnostics", dependencies=[Depends(verify)])
def diagnostics():
    return {key: probe(value) for key, value in ROOTS.items()}


@app.get("/storage/network-diagnostics", dependencies=[Depends(verify)])
def network_diagnostics():
    return {key: {"path": value, **probe(value)} for key, value in ROOTS.items()}


class RevisionOperation(BaseModel):
    root: str
    relative: str
    operation: str

def gateway_root(kind, root):
    if kind not in ROOTS:
        raise ValueError("Invalid storage kind")
    return checked_root(ROOTS[kind], root)

def storage_failure(exc):
    if isinstance(exc, FileExistsError):
        return HTTPException(status_code=409, detail="Target already exists")
    if isinstance(exc, FileNotFoundError):
        return HTTPException(status_code=404, detail="Storage path unavailable")
    if isinstance(exc, ValueError):
        return HTTPException(status_code=400, detail="Invalid storage operation")
    return HTTPException(status_code=503, detail="Storage operation failed")

@app.post("/storage/revisions/begin", dependencies=[Depends(verify)])
def revision_begin(body: RevisionOperation):
    try:
        begin_revision(gateway_root("design", body.root), body.relative, body.operation)
        return {"ok": True}
    except (OSError, ValueError, RuntimeError) as exc:
        raise storage_failure(exc) from None

@app.post("/storage/revisions/finish", dependencies=[Depends(verify)])
def revision_finish(body: RevisionOperation):
    try:
        finish_revision(gateway_root("design", body.root), body.relative, body.operation)
        return {"ok": True}
    except (OSError, ValueError, RuntimeError) as exc:
        raise storage_failure(exc) from None

@app.post("/storage/revisions/abort", dependencies=[Depends(verify)])
def revision_abort(body: RevisionOperation):
    try:
        finish_revision(gateway_root("design", body.root), body.relative, body.operation, abort=True)
        return {"ok": True}
    except (OSError, ValueError, RuntimeError) as exc:
        raise storage_failure(exc) from None

@app.put("/storage/file", dependencies=[Depends(verify)])
async def upload_file(request: Request, kind: str, root: str, relative: str, operation: str = ""):
    try:
        base = gateway_root(kind, root)
        parts = relative_parts(relative)
        target = safe_path(base, relative)
        if kind == "design":
            if len(parts) < 3:
                raise ValueError("Invalid revision file")
            owned_revision(base, "/".join(parts[:2]), operation)
        elif len(parts) != 2 or not re.fullmatch(r"[0-9a-f]{32}\\.(jpg|png|webp|gif)", parts[-1]):
            raise ValueError("Invalid image file")
        digest = hashlib.sha256()
        size = 0
        with exclusive_upload(target) as stream:
            async for chunk in request.stream():
                stream.write(chunk)
                digest.update(chunk)
                size += len(chunk)
        return {"size_bytes": size, "sha256": digest.hexdigest()}
    except (OSError, ValueError, RuntimeError) as exc:
        raise storage_failure(exc) from None

@app.get("/storage/file", dependencies=[Depends(verify)])
def download_file(kind: str, root: str, relative: str):
    try:
        parts = relative_parts(relative)
        if kind == "design" and len(parts) < 3:
            raise ValueError("Invalid revision file")
        if kind == "images" and (len(parts) != 2 or not re.fullmatch(r"[0-9a-f]{32}\.(jpg|png|webp|gif)", parts[-1])):
            raise ValueError("Invalid image file")
        target = safe_path(gateway_root(kind, root), relative)
        if not target.is_file():
            raise FileNotFoundError()
        return FileResponse(target, media_type="application/octet-stream")
    except (OSError, ValueError, RuntimeError) as exc:
        raise storage_failure(exc) from None
