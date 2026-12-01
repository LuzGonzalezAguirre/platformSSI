"""Authenticated diagnostics from the configured Windows gateway."""
import os
import requests
from rest_framework.exceptions import APIException

class StorageProxyUnavailable(APIException):
    status_code = 503
    default_detail = "Storage proxy unavailable or not configured."
    default_code = "storage_proxy_unavailable"

def network_diagnostics():
    url = os.environ.get("TOOLING_PROXY_URL", "").rstrip("/")
    token = os.environ.get("TOOLING_PROXY_TOKEN", "")
    if not url or not token:
        raise StorageProxyUnavailable()
    try:
        response = requests.get(
            url + "/storage/network-diagnostics",
            headers={"Authorization": "Bearer " + token},
            timeout=(3, 20),
            allow_redirects=False,
        )
        if response.status_code != 200:
            raise ValueError("Unexpected status")
        data = response.json()
        result = {}
        for key in ("design", "images"):
            entry = data[key]
            if not isinstance(entry["path"], str) or entry["status"] not in ("ok", "unconfigured", "inaccessible", "write_failed"):
                raise ValueError("Invalid diagnostics")
            if not all(isinstance(entry[field], bool) for field in ("configured", "readable", "writable")):
                raise ValueError("Invalid diagnostics")
            result[key] = {field: entry[field] for field in ("path", "configured", "readable", "writable", "status")}
        return result
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        raise StorageProxyUnavailable() from exc


def transfer_request(method, endpoint, **kwargs):
    url = os.environ.get("TOOLING_PROXY_URL", "").rstrip("/")
    token = os.environ.get("TOOLING_PROXY_TOKEN", "")
    if not url or not token:
        raise OSError("Storage proxy is not configured")
    try:
        response = requests.request(method, url + endpoint,
            headers={"Authorization": "Bearer " + token},
            timeout=(5, 300), allow_redirects=False, **kwargs)
        if response.status_code != 200:
            response.close()
            raise OSError("Storage proxy operation failed")
        return response
    except requests.RequestException as exc:
        raise OSError("Storage proxy unavailable") from exc
