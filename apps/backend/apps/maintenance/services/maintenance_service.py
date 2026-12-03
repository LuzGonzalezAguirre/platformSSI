import os
from collections import defaultdict
from datetime import date, timedelta

import requests
from django.core.cache import cache
from apps.ssi_common.filters.base import FilterContext
from apps.ssi_common.plex_ranges import PLEX_CHUNK_DAYS, date_chunks
from apps.maintenance.services.maintenance_classification import (
    resolve_maintenance_row_bu,
    matches_maintenance_workcenter,
)
from apps.maintenance.services.overview_snapshot_cache import get_cached_response

PROXY_URL    = os.getenv("PLEX_PROXY_URL", "http://host.docker.internal:8001")
PROXY_SECRET = os.getenv("PLEX_PROXY_SECRET", "")
HEADERS      = {"Authorization": f"Bearer {PROXY_SECRET}"}
CACHE_TTL    = 600


def _post(endpoint: str, payload: dict, timeout: int = 45) -> dict:
    def fetch_from_plex() -> dict:
        resp = requests.post(
            f"{PROXY_URL}{endpoint}",
            json=payload,
            headers=HEADERS,
            timeout=timeout,
        )
        resp.raise_for_status()
        return resp.json()

    # Cache raw, BU-independent Plex payloads. All existing formulas, filters,
    # MTBF source rules and manual OEE override logic remain unchanged.
    return get_cached_response(endpoint, payload, fetch_from_plex)


def _round2(value: float) -> float:
    return round(value, 2)


def _row_bu(row: dict) -> str:
    return resolve_maintenance_row_bu(row)


def _filter_rows_by_bu(rows: list[dict], allowed_bu: tuple[str, ...], workcenters: tuple[str, ...] = ()) -> list[dict]:
    allowed = set(allowed_bu)
    return [row for row in rows if _row_bu(row) in allowed and matches_maintenance_workcenter(row, workcenters)]


def _aggregate_kpi_rows(rows: list[dict]) -> dict:
    totals = defaultdict(float)
    for row in rows:
        for field in (
            "operating_hours", "downtime_hours", "down_hours",
            "setup_hours", "idle_hours", "total_failures",
        ):
            totals[field] += float(row.get(field) or 0)

    failures = totals["total_failures"]
    operating = totals["operating_hours"]
    downtime = totals["downtime_hours"]
    failure_hours = max(downtime - totals["setup_hours"], 0)
    planned = operating + downtime

    return {
        "operating_hours": _round2(operating),
        "downtime_hours": _round2(downtime),
        "down_hours": _round2(totals["down_hours"]),
        "setup_hours": _round2(totals["setup_hours"]),
        "idle_hours": _round2(totals["idle_hours"]),
        "total_failures": int(failures),
        "mttr_hours": _round2(failure_hours / failures) if failures else None,
        "mtbf_hours": _round2(operating / failures) if failures else None,
        "availability_pct": _round2(operating * 100 / planned) if planned else None,
    }


def _aggregate_oee_details(details: list[dict]) -> dict | None:
    if not details:
        return None

    totals = defaultdict(float)
    for item in details:
        for field in (
            "good_qty", "scrap_qty", "total_qty",
            "operating_hours", "plan_hours", "ideal_hours_total",
        ):
            totals[field] += float(item.get(field) or 0)

    availability = (
        totals["operating_hours"] * 100 / totals["plan_hours"]
        if totals["plan_hours"] else 0
    )
    performance = (
        totals["ideal_hours_total"] * 100 / totals["operating_hours"]
        if totals["operating_hours"] else 0
    )
    quality = (
        totals["good_qty"] * 100 / totals["total_qty"]
        if totals["total_qty"] else 0
    )
    oee = min(
        (availability / 100) * (performance / 100) * (quality / 100) * 100,
        100,
    )
    return {
        "part_workcenter": "TOTAL",
        "good_qty": totals["good_qty"],
        "scrap_qty": totals["scrap_qty"],
        "total_qty": totals["total_qty"],
        "operating_hours": totals["operating_hours"],
        "plan_hours": totals["plan_hours"],
        "ideal_hours_total": totals["ideal_hours_total"],
        "availability_pct": _round2(availability),
        "performance_pct": _round2(performance),
        "quality_pct": _round2(quality),
        "oee_pct": _round2(oee),
    }


def _oee_periods(start_date: str, end_date: str):
    """Keep short trends daily and annual trends monthly.

    Calling /oee-live once per day made a 365-day Overview issue 365 proxy
    requests. Monthly buckets preserve a useful annual trend with at most 13
    requests (two partial months plus the complete months in between).
    """
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)
    days = (end - start).days + 1

    if days <= 120:
        current = start
        while current <= end:
            yield current, current
            current += timedelta(days=1)
        return

    current = start
    while current <= end:
        if current.month == 12:
            next_month = date(current.year + 1, 1, 1)
        else:
            next_month = date(current.year, current.month + 1, 1)
        period_end = min(next_month - timedelta(days=1), end)
        yield current, period_end
        current = period_end + timedelta(days=1)


class MaintenanceService:

    @staticmethod
    def get_kpis(filter_ctx: FilterContext, *, global_mtbf: bool = False) -> dict:
        global_mtbf = global_mtbf and not filter_ctx.workcenter
        cache_key = filter_ctx.cache_key("maint:kpis:v11:eaton_equipment:" + ("global" if global_mtbf else "scoped"))
        cached = cache.get(cache_key)
        if cached:
            return cached

        scoped_rows = []
        global_operating_hours = 0.0
        global_unplanned_failures = 0
        bu_totals = defaultdict(lambda: {"operating_hours": 0.0, "total_failures": 0})
        for chunk_start, chunk_end in date_chunks(
            filter_ctx.start_date.isoformat(), filter_ctx.end_date.isoformat()
        ):
            response = _post("/maintenance-kpis", {
                "start_date": chunk_start.isoformat(),
                "end_date": chunk_end.isoformat(),
            })
            data = response.get("data") or {}
            # Require the updated proxy; never silently use Down events as
            # Unplanned Maintenance Work Requests.
            if "unplanned_failures" not in data or "operating_hours" not in data:
                raise RuntimeError(
                    "plex-proxyO requiere actualizarse para calcular MTBF "
                    "global con Work Requests Unplanned Maintenance"
                )
            global_unplanned_failures += int(data["unplanned_failures"] or 0)
            global_operating_hours += float(data["operating_hours"] or 0)
            scoped_rows.extend(
                _filter_rows_by_bu(response.get("by_workcenter", []), filter_ctx.bu, filter_ctx.workcenter)
            )
            if not isinstance(response.get("unplanned_by_workcenter"), list) or any(
                "equipment_id" not in row for row in response["unplanned_by_workcenter"]
            ):
                raise RuntimeError(
                    "plex-proxyO requiere actualizarse para desglosar MTBF por BU"
                )
            for row in response.get("by_workcenter", []):
                bu = _row_bu(row)
                if bu in filter_ctx.bu and matches_maintenance_workcenter(row, filter_ctx.workcenter):
                    bu_totals[bu]["operating_hours"] += float(row.get("operating_hours") or 0)
            for row in response["unplanned_by_workcenter"]:
                bu = _row_bu(row)
                if bu in filter_ctx.bu and matches_maintenance_workcenter(row, filter_ctx.workcenter):
                    bu_totals[bu]["total_failures"] += int(row.get("unplanned_failures") or 0)

        kpis = _aggregate_kpi_rows(scoped_rows)
        # MTTR still uses Down events. The MTBF card and Unplanned WR count
        # follow the selected BU(s), except when the user chooses All BUs.
        kpis["down_events"] = kpis["total_failures"]
        selected_failures = sum(item["total_failures"] for item in bu_totals.values())
        selected_operating = sum(item["operating_hours"] for item in bu_totals.values())
        mtbf_failures = global_unplanned_failures if global_mtbf else selected_failures
        mtbf_operating = global_operating_hours if global_mtbf else selected_operating
        kpis["total_failures"] = mtbf_failures
        kpis["mtbf_operating_hours"] = _round2(mtbf_operating)
        kpis["mtbf_hours"] = (
            _round2(mtbf_operating / mtbf_failures) if mtbf_failures else None
        )
        kpis["mtbf_scope"] = "plant" if global_mtbf else "selected_bu"
        kpis["mtbf_by_bu"] = [
            {
                "bu": bu,
                "operating_hours": _round2(values["operating_hours"]),
                "total_failures": values["total_failures"],
                "mtbf_hours": (
                    _round2(values["operating_hours"] / values["total_failures"])
                    if values["total_failures"] else None
                ),
            }
            for bu, values in sorted(bu_totals.items())
            if values["operating_hours"] or values["total_failures"]
        ]
        # Use the identical aggregation as the parent cards, not averages of ratios.
        grouped = defaultdict(list)
        for row in scoped_rows:
            grouped[_row_bu(row)].append(row)
        kpis["metrics_by_bu"] = []
        for bu in sorted(set(grouped) | set(bu_totals)):
            item = _aggregate_kpi_rows(grouped[bu])
            item["down_events"] = item["total_failures"]
            item["failure_hours"] = _round2(max(
                sum(float(row.get("downtime_hours") or 0) - float(row.get("setup_hours") or 0)
                    for row in grouped[bu]), 0))
            item["planned_hours"] = _round2(item["operating_hours"] + item["down_hours"])
            item["total_failures"] = bu_totals[bu]["total_failures"]
            operating = bu_totals[bu]["operating_hours"]
            item["mtbf_hours"] = _round2(operating / item["total_failures"]) if item["total_failures"] else None
            kpis["metrics_by_bu"].append({"bu": bu, **item})
        result = {"data": kpis}
        cache.set(cache_key, result, CACHE_TTL)
        return result


    @staticmethod
    def get_downtime_reasons(start_date: str, end_date: str) -> dict:
        key    = f"maint:reasons:{start_date}:{end_date}"
        cached = cache.get(key)
        if cached:
            return cached
        chunks = list(date_chunks(start_date, end_date))
        if len(chunks) == 1:
            result = _post("/maintenance-downtime-reasons", {
                "start_date": chunks[0][0].isoformat(),
                "end_date": chunks[0][1].isoformat(),
            })
            cache.set(key, result, CACHE_TTL)
            return result

        by_reason = defaultdict(lambda: {"total_events": 0, "total_hours": 0.0})
        for chunk_start, chunk_end in chunks:
            response = _post("/maintenance-downtime-reasons", {
                "start_date": chunk_start.isoformat(),
                "end_date": chunk_end.isoformat(),
            })
            for row in response.get("data", []):
                item = by_reason[row["reason"]]
                item["total_events"] += int(row.get("total_events") or 0)
                item["total_hours"] += float(row.get("total_hours") or 0)

        grand_total = sum(item["total_hours"] for item in by_reason.values())
        data = [
            {
                "reason": reason,
                "total_events": item["total_events"],
                "total_hours": _round2(item["total_hours"]),
                "percentage": _round2(item["total_hours"] * 100 / grand_total) if grand_total else 0,
            }
            for reason, item in by_reason.items()
        ]
        data.sort(key=lambda row: row["total_hours"], reverse=True)
        result = {"data": data, "grand_total_hours": _round2(grand_total)}
        cache.set(key, result, CACHE_TTL)
        return result

    @staticmethod
    def get_downtime_detail(start_date: str, end_date: str, reason: str) -> dict:
        key    = f"maint:detail:{start_date}:{end_date}:{reason}"
        cached = cache.get(key)
        if cached:
            return cached
        rows = []
        for chunk_start, chunk_end in date_chunks(start_date, end_date):
            response = _post("/maintenance-downtime-detail", {
                "start_date": chunk_start.isoformat(),
                "end_date":   chunk_end.isoformat(),
                "reason":     reason,
            })
            rows.extend(response.get("data", []))
        rows.sort(key=lambda row: str(row.get("Log_Date") or row.get("log_date") or ""))
        result = {"data": rows}
        cache.set(key, result, 300)
        return result
    
    @staticmethod
    def get_downtime_by_month(start_date: str, end_date: str) -> dict:
        key    = f"maint:by_month:{start_date}:{end_date}"
        cached = cache.get(key)
        if cached:
            return cached
        chunks = list(date_chunks(start_date, end_date))
        if len(chunks) == 1:
            result = _post("/maintenance-downtime-by-month", {
                "start_date": chunks[0][0].isoformat(),
                "end_date": chunks[0][1].isoformat(),
            })
            cache.set(key, result, CACHE_TTL)
            return result

        data = []
        for chunk_start, chunk_end in chunks:
            response = _post("/maintenance-downtime-by-month", {
                "start_date": chunk_start.isoformat(),
                "end_date": chunk_end.isoformat(),
            })
            data.extend(response.get("data", []))
        data.sort(key=lambda row: (row.get("date", ""), row.get("reason", "")))
        result = {"data": data}
        cache.set(key, result, CACHE_TTL)
        return result
    
    @staticmethod
    def get_oee_live(start_date: str, end_date: str) -> dict | None:
        key    = f"maint:oee_live:{start_date}:{end_date}"
        cached = cache.get(key)
        if cached:
            return cached
        chunks = list(date_chunks(start_date, end_date))
        totals = defaultdict(float)
        found = False
        required_raw = ("operating_hours", "plan_hours", "ideal_hours_total")

        for chunk_start, chunk_end in chunks:
            result = _post(
                "/oee-live",
                {"start_date": chunk_start.isoformat(), "end_date": chunk_end.isoformat()},
                timeout=60,
            )
            raw = result.get("data")
            item = raw.get("total") if raw else None
            if not item:
                continue
            if len(chunks) == 1:
                cache.set(key, item, CACHE_TTL)
                return item
            if len(chunks) > 1 and any(field not in item for field in required_raw):
                raise RuntimeError(
                    "plex-proxyO debe actualizarse antes de consultar OEE en rangos mayores a 168 dias"
                )
            found = True
            for field in (
                "good_qty", "scrap_qty", "total_qty",
                "operating_hours", "plan_hours", "ideal_hours_total",
            ):
                totals[field] += float(item.get(field) or 0)

        if not found:
            return None

        availability = totals["operating_hours"] * 100 / totals["plan_hours"] if totals["plan_hours"] else 0
        performance = totals["ideal_hours_total"] * 100 / totals["operating_hours"] if totals["operating_hours"] else 0
        quality = totals["good_qty"] * 100 / totals["total_qty"] if totals["total_qty"] else 0
        oee = min((availability / 100) * (performance / 100) * (quality / 100) * 100, 100)
        data = {
            "part_workcenter": "TOTAL",
            "good_qty": totals["good_qty"],
            "scrap_qty": totals["scrap_qty"],
            "total_qty": totals["total_qty"],
            "availability_pct": _round2(availability),
            "performance_pct": _round2(performance),
            "quality_pct": _round2(quality),
            "oee_pct": _round2(oee),
        }
        if data:
            cache.set(key, data, CACHE_TTL)
        return data

    @staticmethod
    def get_downtime_reasons_scoped(filter_ctx: FilterContext) -> dict:
        key = filter_ctx.cache_key("maint:reasons:scoped:v3")
        cached = cache.get(key)
        if cached:
            return cached

        by_reason = defaultdict(lambda: {"total_events": 0, "total_hours": 0.0})
        for chunk_start, chunk_end in date_chunks(
            filter_ctx.start_date.isoformat(),
            filter_ctx.end_date.isoformat(),
        ):
            response = _post("/maintenance-downtime-reasons", {
                "start_date": chunk_start.isoformat(),
                "end_date": chunk_end.isoformat(),
            })
            rows = _filter_rows_by_bu(response.get("data", []), filter_ctx.bu, filter_ctx.workcenter)
            for row in rows:
                reason = row.get("reason") or row.get("Reason") or "Sin Razón"
                item = by_reason[reason]
                item["total_events"] += int(row.get("total_events") or row.get("Total_Events") or 0)
                item["total_hours"] += float(row.get("total_hours") or row.get("Total_Hours") or 0)

        grand_total = sum(item["total_hours"] for item in by_reason.values())
        data = [
            {
                "reason": reason,
                "total_events": item["total_events"],
                "total_hours": _round2(item["total_hours"]),
                "percentage": _round2(item["total_hours"] * 100 / grand_total) if grand_total else 0,
            }
            for reason, item in by_reason.items()
        ]
        data.sort(key=lambda row: row["total_hours"], reverse=True)
        result = {"data": data, "grand_total_hours": _round2(grand_total)}
        cache.set(key, result, CACHE_TTL)
        return result

    @staticmethod
    def get_downtime_detail_scoped(filter_ctx: FilterContext, reason: str) -> dict:
        key = filter_ctx.cache_key(f"maint:detail:scoped:v3:{reason}")
        cached = cache.get(key)
        if cached:
            return cached

        rows = []
        for chunk_start, chunk_end in date_chunks(
            filter_ctx.start_date.isoformat(),
            filter_ctx.end_date.isoformat(),
        ):
            response = _post("/maintenance-downtime-detail", {
                "start_date": chunk_start.isoformat(),
                "end_date": chunk_end.isoformat(),
                "reason": reason,
            })
            rows.extend(_filter_rows_by_bu(response.get("data", []), filter_ctx.bu, filter_ctx.workcenter))

        rows.sort(key=lambda row: str(row.get("Log_Date") or row.get("log_date") or ""))
        result = {"data": rows}
        cache.set(key, result, 300)
        return result

    @staticmethod
    def get_downtime_by_month_scoped(filter_ctx: FilterContext) -> dict:
        detail = MaintenanceService.get_downtime_detail_scoped(filter_ctx, "")
        aggregated = defaultdict(lambda: {"total_events": 0, "total_hours": 0.0})

        for row in detail.get("data", []):
            raw_date = str(row.get("Log_Date") or row.get("log_date") or "")[:10]
            reason = row.get("Reason") or row.get("reason") or "Sin Razón"
            if not raw_date:
                continue
            key = (raw_date, reason)
            aggregated[key]["total_events"] += 1
            aggregated[key]["total_hours"] += float(row.get("Log_Hours") or row.get("log_hours") or 0)

        data = [
            {
                "date": day,
                "reason": reason,
                "total_events": values["total_events"],
                "total_hours": _round2(values["total_hours"]),
            }
            for (day, reason), values in aggregated.items()
        ]
        data.sort(key=lambda row: (row["date"], row["reason"]))
        return {"data": data}

    @staticmethod
    def get_oee_live_scoped(filter_ctx: FilterContext) -> dict | None:
        key = filter_ctx.cache_key("maint:oee_live:scoped:v4")
        cached = cache.get(key)
        if cached:
            return cached

        details = []
        for chunk_start, chunk_end in date_chunks(
            filter_ctx.start_date.isoformat(),
            filter_ctx.end_date.isoformat(),
        ):
            result = _post(
                "/oee-live",
                {
                    "start_date": chunk_start.isoformat(),
                    "end_date": chunk_end.isoformat(),
                },
                timeout=60,
            )
            raw = result.get("data") or {}
            details.extend(
                _filter_rows_by_bu(raw.get("details", []), filter_ctx.bu, filter_ctx.workcenter)
            )

        data = _aggregate_oee_details(details)
        if data is not None:
            grouped = defaultdict(list)
            for row in details:
                grouped[_row_bu(row)].append(row)
            data["by_bu"] = [
                {"bu": bu, **_aggregate_oee_details(rows)}
                for bu, rows in sorted(grouped.items())
            ]
            cache.set(key, data, CACHE_TTL)
        return data

    @staticmethod
    def get_oee_trend_live_scoped(filter_ctx: FilterContext) -> list:
        key = filter_ctx.cache_key("maint:oee_trend_live:scoped:v3")
        cached = cache.get(key)
        if cached:
            return cached

        result = []
        for period_start, period_end in _oee_periods(
            filter_ctx.start_date.isoformat(),
            filter_ctx.end_date.isoformat(),
        ):
            try:
                resp = _post(
                    "/oee-live",
                    {
                        "start_date": period_start.isoformat(),
                        "end_date": period_end.isoformat(),
                    },
                    timeout=60,
                )
                raw = resp.get("data") or {}
                details = _filter_rows_by_bu(raw.get("details", []), filter_ctx.bu, filter_ctx.workcenter)
                data = _aggregate_oee_details(details)
                if data and data.get("oee_pct", 0) > 0:
                    result.append({
                        "date": period_end.isoformat(),
                        "oee_pct": data["oee_pct"],
                        "availability_pct": data["availability_pct"],
                        "performance_pct": data["performance_pct"],
                        "quality_pct": data["quality_pct"],
                    })
            except Exception:
                pass

        cache.set(key, result, 3600)
        return result

    @staticmethod
    def get_oee_trend_live(start_date: str, end_date: str) -> list:
        key    = f"maint:oee_trend_live:{start_date}:{end_date}"
        cached = cache.get(key)
        if cached:
            return cached

        result  = []
        for period_start, period_end in _oee_periods(start_date, end_date):
            try:
                resp = _post("/oee-live", {
                    "start_date": period_start.isoformat(),
                    "end_date": period_end.isoformat(),
                }, timeout=60)
                raw  = resp.get("data")
                data = raw.get("total") if raw else None
                if data and data.get("oee_pct", 0) > 0:
                    result.append({
                        "date":             period_end.isoformat(),
                        "oee_pct":          round(data["oee_pct"], 2),
                        "availability_pct": round(data["availability_pct"], 2),
                        "performance_pct":  round(data["performance_pct"], 2),
                        "quality_pct":      round(data["quality_pct"], 2),
                    })
            except Exception:
                pass
    
        cache.set(key, result, 3600)
        return result
