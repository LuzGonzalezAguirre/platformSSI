"""Read-only access to the existing Q-Wall catalog."""
import requests
from django.conf import settings
from rest_framework.exceptions import APIException


class CatalogUnavailable(APIException):
    status_code = 502
    default_detail = "Q-Wall catalog is unavailable."
    default_code = "catalog_unavailable"


def catalog_rows(path, params=None):
    try:
        response = requests.get(
            f"{settings.QWALL_PROXY_URL.rstrip('/')}/settings/{path}",
            params=params, headers={"Authorization": f"Bearer {settings.QWALL_PROXY_TOKEN}"},
            timeout=15,
        )
        response.raise_for_status()
        data = response.json()["data"]
        if not isinstance(data, list) or any(not isinstance(row, dict) for row in data):
            raise ValueError("Invalid catalog response")
        return data
    except (requests.RequestException, ValueError, KeyError, TypeError):
        raise CatalogUnavailable() from None


def business_units():
    return [{"bu_id": row["bu_id"], "bu_name": row["bu_name"]}
            for row in catalog_rows("business-units")]


def part_numbers(bu_id):
    return [{"pn_id": row["pn_id"], "ssiPN": row["ssiPN"], "bu_id": row["bu_id"]}
            for row in catalog_rows("part-numbers", {"bu_id": bu_id})
            if str(row["bu_id"]) == str(bu_id)]
