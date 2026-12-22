"""Validate required runtime environment values without revealing them."""
import os


def require_env(name: str) -> str:
    value = os.environ.get(name)
    if value is None or not value.strip():
        raise RuntimeError(f"Required environment variable {name} is not configured.")
    if value.strip().lower().startswith("replace-with-"):
        raise RuntimeError(f"Required environment variable {name} is still a template placeholder.")
    return value
