"""
Proxy views for CCS SQL Server data (attendance barcode + chair control).
These views forward requests to qwall-proxy, which holds the Integrated Security connection.
"""
 
import os
import requests
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status as http_status
from apps.production.models import CcsAttendanceRecord
from apps.production.serializers.assistance import CcsAttendanceBulkSerializer
from apps.production.services.attendance_policy import AttendancePolicy
from django.db import transaction
 
PROXY_URL   = os.getenv("QWALL_PROXY_URL",   "http://host.docker.internal:8002")
PROXY_TOKEN = os.getenv("QWALL_PROXY_TOKEN", "")
HEADERS     = {"Authorization": f"Bearer {PROXY_TOKEN}"}
TIMEOUT     = 30
 
 
def _proxy_post(path: str, body: dict) -> Response:
    try:
        resp = requests.post(f"{PROXY_URL}{path}", json=body, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        return Response(resp.json())
    except requests.HTTPError as e:
        return Response({"error": e.response.text}, status=e.response.status_code)
    except Exception as e:
        return Response({"error": str(e)}, status=502)
 
 
def _proxy_get(path: str, params: dict | None = None) -> Response:
    try:
        resp = requests.get(f"{PROXY_URL}{path}", params=params, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        return Response(resp.json())
    except requests.HTTPError as e:
        return Response({"error": e.response.text}, status=e.response.status_code)
    except Exception as e:
        return Response({"error": str(e)}, status=502)
 
 
def _proxy_patch(path: str, body: dict) -> Response:
    try:
        resp = requests.patch(f"{PROXY_URL}{path}", json=body, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        return Response(resp.json())
    except requests.HTTPError as e:
        return Response({"error": e.response.text}, status=e.response.status_code)
    except Exception as e:
        return Response({"error": str(e)}, status=502)
 
 
def _proxy_delete(path: str) -> Response:
    try:
        resp = requests.delete(f"{PROXY_URL}{path}", headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        return Response(resp.json())
    except requests.HTTPError as e:
        return Response({"error": e.response.text}, status=e.response.status_code)
    except Exception as e:
        return Response({"error": str(e)}, status=502)
 
 
# ── Attendance (Daily Manual Grid) ───────────────────────────────────────────
 
def _infer_shift(hours, turno, status):
    if status == "absent" or float(hours) == 0:
        return "none"
    full_h = 11.0 if turno == "B" else 12.0
    h = float(hours)
    if h >= full_h:
        return "full"
    if h >= 8:
        return "overtime"
    return "partial"
 
 
class CcsAttendanceDailyView(APIView):
    permission_classes = [IsAuthenticated]
 
    def get(self, request):
        from apps.production.models import PlantEmployee, CcsAttendanceRecord
        date_str = request.query_params.get("date")
        turno    = request.query_params.get("turno")
 
        qs = PlantEmployee.objects.filter(is_active=True)
        if turno:
            qs = qs.filter(turno=turno)
        qs = qs.order_by("name")
 
        att_map = {}
        if date_str:
            att_map = {
                r.ccs_employee_id: r
                for r in CcsAttendanceRecord.objects.filter(date=date_str)
            }
 
        result = []
        for emp in qs:
            rec    = att_map.get(emp.id)
            status = rec.status if rec else "present"
            hours  = str(rec.hours) if rec else "12.00"
            result.append({
                "employee_id":   emp.id,
                "employee_name": emp.name,
                "turno":         emp.turno,
                "barcode_id":    emp.barcode_id,
                "date":          date_str,
                "status":        status,
                "shift":         _infer_shift(hours, emp.turno, status),
                "hours":         hours,
                "id":            rec.id if rec else None,
                "recorded_at":   rec.recorded_at.isoformat() if rec else None,
            })
        return Response(result)
 
    def post(self, request):
        from apps.production.models import CcsAttendanceRecord
        records = request.data.get("records", [])
        saved = 0
        for r in records:
            h = 0.0 if r.get("status") == "absent" else float(r.get("hours", 12.0))
            CcsAttendanceRecord.objects.update_or_create(
                ccs_employee_id=r["employee_id"],
                date=r["date"],
                defaults={
                    "turno":       r["turno"],
                    "status":      r["status"],
                    "hours":       h,
                    "recorded_by": request.user,
                },
            )
            saved += 1
        return Response({"saved": saved})
 
 
# ── Attendance (Barcode Check-In/Out) ─────────────────────────────────────────
 
class CcsCheckInView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        return _proxy_post("/attendance/check-in", request.data)
 
 
class CcsCheckOutView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        return _proxy_post("/attendance/check-out", request.data)
 
 
class CcsOvertimeView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        return _proxy_post("/attendance/overtime", request.data)
 
 
class CcsTodayStatusView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        return _proxy_get("/attendance/today-status", {"barcode_id": request.query_params.get("barcode_id")})
 
 
class CcsAttendanceRecordsView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        return _proxy_post("/attendance/records", request.data)
 
 
class CcsAttendanceKpisView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        return _proxy_post("/attendance/kpis", request.data)
 
 
def _employee_dict(emp):
    return {
        "id":         emp.id,
        "barcode_id": emp.barcode_id,
        "name":       emp.name,
        "department": emp.department,
        "turno":      emp.turno,
        "is_active":  emp.is_active,
        "created_at": emp.created_at,
    }
 
 
class CcsEmployeesView(APIView):
    permission_classes = [IsAuthenticated]
 
    def get(self, request):
        from apps.production.models import PlantEmployee
        include_inactive = request.query_params.get("include_inactive") in ("true", "1", "True")
        qs = PlantEmployee.objects.all()
        if not include_inactive:
            qs = qs.filter(is_active=True)
        department = request.query_params.get("department")
        if department:
            qs = qs.filter(department=department)
        return Response({"data": [_employee_dict(e) for e in qs.order_by("name")]})
 
    def post(self, request):
        from apps.production.models import PlantEmployee
        emp = PlantEmployee.objects.create(
            name=request.data.get("name", ""),
            department=request.data.get("department", "Assembly"),
            turno=request.data.get("turno", "A"),
            barcode_id=request.data.get("barcode_id", ""),
        )
        return Response(_employee_dict(emp))
 
 
class CcsEmployeeDetailView(APIView):
    permission_classes = [IsAuthenticated]
 
    def patch(self, request, pk):
        from apps.production.models import PlantEmployee
        try:
            emp = PlantEmployee.objects.get(pk=pk)
        except PlantEmployee.DoesNotExist:
            return Response({"error": "Not found"}, status=http_status.HTTP_404_NOT_FOUND)
        for field in ("name", "department", "turno", "barcode_id"):
            if field in request.data:
                setattr(emp, field, request.data[field])
        emp.save()
        return Response(_employee_dict(emp))
 
    def delete(self, request, pk):
        from apps.production.models import PlantEmployee
        try:
            emp = PlantEmployee.objects.get(pk=pk)
        except PlantEmployee.DoesNotExist:
            return Response({"error": "Not found"}, status=http_status.HTTP_404_NOT_FOUND)
        emp.is_active = False
        emp.save(update_fields=["is_active"])
        return Response(_employee_dict(emp))
 
 
# ── Chair Control (Ley Silla) ─────────────────────────────────────────────────
 
class ChairKpisView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        return _proxy_post("/chairs/kpis", request.data)
 
 
class ChairBreaksView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        return _proxy_post("/chairs/breaks", request.data)
 
 
class ChairDailyChartView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        return _proxy_post("/chairs/daily-chart", request.data)
 
 
class ChairTurnoChartView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        return _proxy_post("/chairs/turno-chart", request.data)

class CcsEmployeeReactivateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk: int):
        return _proxy_post(f"/attendance/employees/{pk}/reactivate", {})


class CcsAttendanceDailyView(APIView):
    permission_classes = [IsAuthenticated]
 
    def get(self, request):
        date_str = request.query_params.get("date")
        turno    = request.query_params.get("turno")
 
        # 1. Employees from SQL Server via proxy (returns defaults for status/hours)
        employees_resp = _proxy_get("/attendance/daily", {"date": date_str, "turno": turno})
        if employees_resp.status_code != 200:
            return employees_resp
        employees = list(employees_resp.data)
 
        # 2. Overlay PostgreSQL attendance records for that date
        if date_str:
            att_map = {
                r.ccs_employee_id: r
                for r in CcsAttendanceRecord.objects.filter(date=date_str)
            }
            for emp in employees:
                rec = att_map.get(emp["employee_id"])
                if rec:
                    emp["id"]          = rec.id
                    emp["status"]      = rec.status
                    emp["hours"]       = str(rec.hours)
                    emp["recorded_at"] = rec.recorded_at.isoformat() if rec.recorded_at else None
 
        return Response(employees)
 
    def post(self, request):
        serializer = CcsAttendanceBulkSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
 
        records = serializer.validated_data["records"]
        saved   = 0
 
        with transaction.atomic():
            for r in records:
                status_value = r["status"]
                CcsAttendanceRecord.objects.update_or_create(
                    ccs_employee_id=r["employee_id"],
                    date=r["date"],
                    defaults={
                        "turno":       r["turno"],
                        "status":      status_value,
                        "hours":       AttendancePolicy.resolve_hours(
                            status_value, r.get("hours", 0),
                        ),
                        "recorded_by": request.user,
                    },
                )
                saved += 1
 
        summary = AttendancePolicy.summarize([
            {"status": r["status"], "hours": r.get("hours", 0)} for r in records
        ])
 
        return Response({"saved": saved, "summary": summary})

# PackAndShip: CCS read-only integration via authenticated Q-Wall proxy.
class PackAndShipBusinessUnitsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Same CCS catalog as Q-Wall, without requiring Q-Wall settings access.
        return _proxy_get("/settings/business-units")



def _pack_ship_bu_ids(query_params):
    """Accept repeated Q-Wall BU IDs; forward them as a validated CSV to CCS."""
    raw = query_params.getlist("bu_id")
    if not raw:
        return None
    if len(raw) > 30:
        raise ValueError("Select no more than 30 business units")
    try:
        ids = sorted(set(int(item) for item in raw))
    except (ValueError, TypeError):
        raise ValueError("bu_id must contain positive integers")
    if any(item <= 0 for item in ids):
        raise ValueError("bu_id must contain positive integers")
    return ",".join(str(item) for item in ids)


class _PackAndShipReportView(APIView):
    permission_classes = [IsAuthenticated]
    resource = ""

    def get(self, request):
        from datetime import date, timedelta
        from django.utils.dateparse import parse_date
        today = date.today()
        start = request.query_params.get("start_date", (today - timedelta(days=7)).isoformat())
        end = request.query_params.get("end_date", today.isoformat())
        start_date, end_date = parse_date(start), parse_date(end)
        if not start_date or not end_date or end_date < start_date or (end_date - start_date).days > 366:
            return Response({"error": "Invalid date range (maximum 366 days)"}, status=400)
        params = {"start_date": start, "end_date": end}
        try:
            bu_ids = _pack_ship_bu_ids(request.query_params)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=400)
        if bu_ids:
            params["bu_id"] = bu_ids
        if self.resource not in ("kpis", "trends"):
            raw_limit = request.query_params.get("limit", "500")
            try:
                limit = int(raw_limit)
                if not 1 <= limit <= 2000:
                    raise ValueError()
            except (ValueError, TypeError):
                return Response({"error": "limit must be between 1 and 2000"}, status=400)
            params["limit"] = limit
        return _proxy_get("/pack-and-ship/" + self.resource, params)

class PackAndShipKpisView(_PackAndShipReportView):
    resource = "kpis"

class PackAndShipPalletsView(_PackAndShipReportView):
    resource = "pallets"

class PackAndShipPiecesView(_PackAndShipReportView):
    resource = "pieces"

class PackAndShipIncidentsView(_PackAndShipReportView):
    resource = "incidents"


class PackAndShipClosedPalletsView(_PackAndShipReportView):
    resource = "closed-pallets"

class PackAndShipTrendsView(_PackAndShipReportView):
    resource = "trends"

class PackAndShipPalletPiecesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, container_id: int):
        raw = request.query_params.get("limit", "2000")
        try:
            limit = int(raw)
            if not 1 <= limit <= 2000:
                raise ValueError()
        except (ValueError, TypeError):
            return Response({"error": "limit must be between 1 and 2000"}, status=400)
        return _proxy_get(f"/pack-and-ship/pallets/{container_id}/pieces", {"limit": limit})

class PackAndShipBlockedView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            bu_ids = _pack_ship_bu_ids(request.query_params)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=400)
        params = {"limit": 2000}
        if bu_ids:
            params["bu_id"] = bu_ids
        return _proxy_get("/pack-and-ship/blocked", params)

class PackAndShipFindPieceView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serial = request.query_params.get("serial", "").strip()
        if not serial or len(serial) > 128:
            return Response({"error": "serial must contain 1 to 128 characters"}, status=400)
        try:
            bu_ids = _pack_ship_bu_ids(request.query_params)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=400)
        params = {"serial": serial}
        if bu_ids:
            params["bu_id"] = bu_ids
        return _proxy_get("/pack-and-ship/pieces/find", params)


class PackAndShipExportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from datetime import date
        from django.http import HttpResponse
        from apps.production.services.pack_ship_export import SCHEMAS, build_workbook, matches_report

        q = request.query_params
        scope = q.get("scope", "pallets")
        allowed = {"pallets", "pieces", "closed-pallets", "incidents", "blocked", "all", "pallet", "serial"}
        if scope not in allowed:
            return Response({"error": "Invalid export scope"}, status=400)
        try:
            bu = _pack_ship_bu_ids(q)
            if scope not in ("pallet", "serial", "blocked"):
                start, end = date.fromisoformat(q.get("start_date", "")), date.fromisoformat(q.get("end_date", ""))
                if end < start or (end - start).days > 366:
                    raise ValueError("Invalid date range")
            if scope == "pallet":
                container_id = int(q.get("container_id", "0"))
                if container_id <= 0:
                    raise ValueError("Invalid pallet")
            if scope == "serial":
                serial = q.get("serial", "").strip()
                if not serial or len(serial) > 128:
                    raise ValueError("Invalid serial")
        except (ValueError, TypeError) as exc:
            return Response({"error": str(exc)}, status=400)

        params = {}
        if scope not in ("pallet", "serial", "blocked"):
            params.update(start_date=start.isoformat(), end_date=end.isoformat())
        if bu and scope != "pallet":
            params["bu_id"] = bu
        filters = {k: q.get(k, "") for k in ("search", "part_number", "operator", "status")}
        if any(len(v) > 256 for v in filters.values()):
            return Response({"error": "Filter too long"}, status=400)
        resources = ["kpis", "pallets", "closed-pallets", "pieces", "incidents", "blocked", "trends"] if scope == "all" else [scope]
        sheets = []
        total = 0
        max_rows = 100000
        for resource in resources:
            proxy_path = resource
            schema = resource
            args = dict(params)
            if resource == "blocked":
                args.pop("start_date", None)
                args.pop("end_date", None)
            elif resource == "pallet":
                proxy_path = f"pallets/{container_id}/pieces"
                schema = "pieces"
            elif resource == "serial":
                proxy_path = "pieces/find"
                schema = "pieces"
                args["serial"] = serial

            rows = []
            offset = 0
            paged = resource not in ("kpis", "trends")
            while True:
                page_args = {**args, "offset": offset, "limit": 2000} if paged else args
                reply = _proxy_get("/pack-and-ship/" + proxy_path, page_args)
                if reply.status_code != 200:
                    return reply
                batch = reply.data.get("data")
                if not isinstance(batch, list):
                    return Response({"error": "Unexpected CCS response"}, status=502)
                total += len(batch)
                if total > max_rows:
                    return Response({"error": "Export exceeds 100,000 records; select a shorter date range"}, status=413)
                if scope in ("pallets", "pieces"):
                    rows.extend(row for row in batch if matches_report(row, resource, **filters))
                else:
                    rows.extend(batch)
                if not paged or len(batch) < 2000:
                    break
                offset += len(batch)
            name, columns = SCHEMAS[schema]
            sheets.append((name, columns, rows))

        metadata = {"Reporte": scope, "Inicio UTC": params.get("start_date", "Sin filtro"),
                    "Fin UTC": params.get("end_date", "Sin filtro"),
                    "BU IDs": bu or "Todas", "Zona horaria de registros": "America/Tijuana"}
        if scope in ("pallets", "pieces"):
            metadata.update(filters)
        elif scope == "pallet":
            metadata["Pallet ID"] = container_id
        elif scope == "serial":
            metadata["Serial"] = serial
        filename = f"pack-and-ship-{scope}"
        if scope == "pallet":
            filename += f"-{container_id}"
        elif "start_date" in params:
            filename += f"-{params['start_date']}-{params['end_date']}"
        response = HttpResponse(build_workbook(sheets, metadata),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        response["Content-Disposition"] = f'attachment; filename="{filename}.xlsx"'
        return response
