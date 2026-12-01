"""Private Windows storage gateway. Only configured roots are accessible."""
import os
import secrets
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from storage import probe, resolve_root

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
