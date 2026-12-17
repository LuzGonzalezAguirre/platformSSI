import base64
import pyodbc
import traceback
from fastapi import FastAPI, HTTPException, Query, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel

from config import require_env
from scan_rules_router import router as scan_rules_router
from designer_router import router as designer_router

app    = FastAPI()
bearer = HTTPBearer()


TOKEN = require_env("QWALL_PROXY_TOKEN")
CONN_STR = require_env("QWALL_DB_CONN_STR")


def verify(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    if creds.credentials != TOKEN:
        raise HTTPException(status_code=401, detail="Unauthorized")


def get_conn():
    return pyodbc.connect(CONN_STR, timeout=10)


app.include_router(scan_rules_router, prefix="/scan-rules", tags=["Scan Rules"])
app.include_router(designer_router, prefix="/designer", tags=["Q-Wall Designer"])


@app.get("/health")
def health():
    return {"status": "ok"}


# ── Models ────────────────────────────────────────────────────────────────────

class DateRange(BaseModel):
    start_date: str
    end_date:   str
    bu_ids:     list[int] | None = None


class RejectionReportBody(BaseModel):
    start_date: str
    end_date:   str
    bu_id:      int | None = None


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.post("/inspections", dependencies=[Depends(verify)])
def get_inspections(body: DateRange):
    if body.bu_ids:
        placeholders = ", ".join(str(int(b)) for b in body.bu_ids)
        bu_filter = f"AND COALESCE(i.bu_id, pn.bu_id) IN ({placeholders})"
    else:
        bu_filter = ""

    query = f"""
    SELECT
        i.inspection_id,
        p.frameSN                                       AS serial_ssi,
        p.fpcaSN                                        AS serial_volvo,
        p.workOrder                                     AS work_order,
        pn.ssiPN                                        AS part_number,
        COALESCE(i.bu_id, pn.bu_id)                    AS bu_id,
        bu.bu_name                                      AS bu_name,
        u.name                                          AS inspector,
        CASE i.inspection_type
            WHEN 1 THEN 'Inspection 1'
            WHEN 2 THEN 'Inspection 2'
            WHEN 3 THEN 'Inspection 3'
        END                                             AS inspection_type,
        CASE i.overall_result
            WHEN 1 THEN 'PASS'
            WHEN 0 THEN 'FAIL'
        END                                             AS result,
        ISNULL(
            STUFF((
                SELECT ', ' + fm2.description
                FROM ssi_InspectionResults ir2
                INNER JOIN ssi_ResultFailModes rfm2 ON ir2.result_id     = rfm2.result_id
                INNER JOIN ssi_FailModes       fm2  ON rfm2.fail_mode_id = fm2.fail_mode_id
                WHERE ir2.inspection_id = i.inspection_id
                ORDER BY fm2.fail_mode_id
                FOR XML PATH(''), TYPE
            ).value('.', 'NVARCHAR(MAX)'), 1, 2, '')
        , '')                                           AS fail_modes,
        ISNULL(
            STUFF((
                SELECT ', ' + fm2.fail_code
                FROM ssi_InspectionResults ir2
                INNER JOIN ssi_ResultFailModes rfm2 ON ir2.result_id     = rfm2.result_id
                INNER JOIN ssi_FailModes       fm2  ON rfm2.fail_mode_id = fm2.fail_mode_id
                WHERE ir2.inspection_id = i.inspection_id
                ORDER BY fm2.fail_mode_id
                FOR XML PATH(''), TYPE
            ).value('.', 'NVARCHAR(MAX)'), 1, 2, '')
        , '')                                           AS fail_mode_codes,
        CAST(i.started_at  AS DATE)                     AS inspection_date,
        CONVERT(VARCHAR(8), i.started_at,  108)         AS time_start,
        CONVERT(VARCHAR(8), i.finished_at, 108)         AS time_end,
        DATEDIFF(SECOND, i.started_at, i.finished_at)   AS duration_seconds,
        DATEPART(WEEK, i.started_at)                    AS week_number,
        DATENAME(MONTH, i.started_at)                   AS month_name
    FROM ssi_Inspections   i
    INNER JOIN ssi_Products    p   ON i.product_id = p.product_id
    INNER JOIN ssi_PartNumbers pn  ON p.pn_id      = pn.pn_id
    LEFT JOIN ssi_BusinessUnits bu ON bu.bu_id = COALESCE(i.bu_id, pn.bu_id)
    INNER JOIN ssi_Users       u   ON i.user_id    = u.user_id
    WHERE CAST(i.started_at AS DATE) BETWEEN ? AND ?
    {bu_filter}
    ORDER BY i.started_at DESC
    """
    try:
        conn   = get_conn()
        cursor = conn.cursor()
        cursor.execute(query, body.start_date, body.end_date)
        columns = [col[0] for col in cursor.description]
        rows    = [dict(zip(columns, row)) for row in cursor.fetchall()]
        conn.close()
        for r in rows:
            if hasattr(r.get("inspection_date"), "isoformat"):
                r["inspection_date"] = r["inspection_date"].isoformat()
        return {"data": rows}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/inspection-point-fails", dependencies=[Depends(verify)])
def inspection_point_fails(start_date: str, end_date: str, bu_id: int | None = None):
    bu_filter = f"AND ip.bu_id = {int(bu_id)}" if bu_id else ""
    sql = f"""
        SELECT
            ip.inspection_point_id,
            ip.point_name,
            p.workOrder AS work_order
        FROM ssi_InspectionResults ir
        INNER JOIN ssi_Inspections     i  ON ir.inspection_id       = i.inspection_id
        INNER JOIN ssi_InspectionPoints ip ON ir.inspection_point_id = ip.inspection_point_id
        INNER JOIN ssi_Products        p  ON i.product_id           = p.product_id
        WHERE ir.status = 0
          AND CAST(i.started_at AS DATE) BETWEEN ? AND ?
          {bu_filter}
    """
    try:
        conn   = get_conn()
        cursor = conn.cursor()
        cursor.execute(sql, start_date, end_date)
        cols = [d[0] for d in cursor.description]
        rows = [dict(zip(cols, row)) for row in cursor.fetchall()]
        conn.close()
        return {"data": rows}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/rejection-report", dependencies=[Depends(verify)])
def rejection_report(body: RejectionReportBody):
    bu_filter = f"AND ip.bu_id = {int(body.bu_id)}" if body.bu_id else ""

    sql = f"""
        SELECT
            ir.result_id,
            ir.inspection_id,
            i.started_at,
            ip.inspection_point_id,
            ip.point_name,
            ip.bu_id,
            bu.bu_name,
            fm.fail_mode_id,
            fm.fail_code,
            fm.description      AS fail_description,
            p.volvoSerialNumber AS serial_number,
            p.frameSN,
            p.fpcaSN,
            p.workOrder,
            u.name              AS inspector_name,
            CASE WHEN rp.photo_id IS NOT NULL THEN 1 ELSE 0 END AS has_photo
        FROM ssi_InspectionResults ir
        INNER JOIN ssi_Inspections i
            ON ir.inspection_id = i.inspection_id
        INNER JOIN ssi_InspectionPoints ip
            ON ir.inspection_point_id = ip.inspection_point_id
        INNER JOIN ssi_BusinessUnits bu
            ON ip.bu_id = bu.bu_id
        INNER JOIN ssi_ResultFailModes rfm
            ON ir.result_id = rfm.result_id
        INNER JOIN ssi_FailModes fm
            ON rfm.fail_mode_id = fm.fail_mode_id
        INNER JOIN ssi_Products p
            ON i.product_id = p.product_id
        INNER JOIN ssi_Users u
            ON i.user_id = u.user_id
        LEFT JOIN ssi_RejectionPhotos rp
            ON i.inspection_id = rp.inspection_id
        WHERE ir.status = 0
          AND CAST(i.started_at AS DATE) BETWEEN ? AND ?
          {bu_filter}
        ORDER BY fm.description, p.volvoSerialNumber, i.started_at DESC
    """
    import traceback  # agregar
    try:
        conn   = get_conn()
        cursor = conn.cursor()
        cursor.execute(sql, body.start_date, body.end_date)
        cols = [d[0] for d in cursor.description]
        rows = [dict(zip(cols, row)) for row in cursor.fetchall()]
        conn.close()
        for r in rows:
            if r.get("started_at") and hasattr(r["started_at"], "isoformat"):
                r["started_at"] = r["started_at"].isoformat()
        return {"data": rows}
    except Exception:
        tb = traceback.format_exc()
        print(tb)
        raise HTTPException(status_code=500, detail=tb)
@app.get("/rejection-photo/{inspection_id}", dependencies=[Depends(verify)])
def rejection_photo(inspection_id: int):
    try:
        conn   = get_conn()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT photo_data, taken_at FROM ssi_RejectionPhotos WHERE inspection_id = ?",
            inspection_id,
        )
        row = cursor.fetchone()
        conn.close()
        if not row:
            raise HTTPException(status_code=404, detail="No photo found")
        photo_b64 = base64.b64encode(bytes(row[0])).decode("utf-8")
        taken_at  = row[1].isoformat() if row[1] else None
        return {"photo_b64": photo_b64, "taken_at": taken_at}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
# apps/qwall-proxy/main.py — agregar

@app.get("/part-numbers", dependencies=[Depends(verify)])
def get_part_numbers():
    sql = """
        SELECT pn.pn_id, pn.ssiPN, pn.volvoProductNumber, pn.bu_id, bu.bu_name
        FROM ssi_PartNumbers pn
        INNER JOIN ssi_BusinessUnits bu ON pn.bu_id = bu.bu_id
        ORDER BY bu.bu_name, pn.ssiPN
    """
    try:
        conn   = get_conn()
        cursor = conn.cursor()
        cursor.execute(sql)
        cols = [d[0] for d in cursor.description]
        rows = [dict(zip(cols, row)) for row in cursor.fetchall()]
        conn.close()
        return {"data": rows}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/piece-flags/count", dependencies=[Depends(verify)])
def piece_flags_count(start_date: str, end_date: str, bu_ids: list[int] | None = Query(None)):
    if bu_ids:
        placeholders = ", ".join(str(int(b)) for b in bu_ids)
        bu_filter = f"AND COALESCE(i.bu_id, pn.bu_id) IN ({placeholders})"
    else:
        bu_filter = ""
    sql = f"""
        SELECT COUNT(*) AS flag_count
        FROM ssi_PieceFlagRecords pfr
        LEFT JOIN ssi_Inspections i ON pfr.inspection_id = i.inspection_id
        INNER JOIN ssi_Products    p  ON pfr.product_id = p.product_id
        INNER JOIN ssi_PartNumbers pn ON p.pn_id         = pn.pn_id
        WHERE CAST(pfr.created_at AS DATE) BETWEEN ? AND ?
        {bu_filter}
    """
    try:
        conn = get_conn()
        cursor = conn.cursor()
        cursor.execute(sql, start_date, end_date)
        row = cursor.fetchone()
        conn.close()
        return {"flag_count": int(row[0]) if row else 0}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/piece-flags", dependencies=[Depends(verify)])
def piece_flags(start_date: str, end_date: str, bu_id: int | None = None,
                bu_ids: list[int] | None = Query(None)):
    """Detalle de flags (solo lectura) para cruzar en memoria contra inspecciones
    por inspection_id — una sola consulta para todo el rango, nunca por fila."""
    selected = bu_ids or ([bu_id] if bu_id is not None else [])
    placeholders = ", ".join(str(int(b)) for b in selected)
    bu_filter = f"AND COALESCE(i.bu_id, pn.bu_id) IN ({placeholders})" if selected else ""
    # Same proven join and GROUP BY as the CCS verification query.
    # Aggregate once per flag so multiple photos never duplicate the flag row.
    sql = f"""
        SELECT
            pfr.flag_id,
            pfr.inspection_id,
            pfr.created_at,
            i.started_at AS inspection_started_at,
            point.point_name,
            pfr.comment,
            p.workOrder AS work_order,
            p.volvoSerialNumber AS serial_number,
            p.frameSN AS frame_sn,
            p.fpcaSN AS fpca_sn,
            pn.ssiPN AS part_number,
            pn.volvoProductNumber AS model,
            COALESCE(i.bu_id, pn.bu_id) AS bu_id,
            bu.bu_name,
            u.name AS inspector_name,
            fm.fail_code AS fail_mode_code,
            fm.description AS fail_mode_name,
            COUNT(rp.photo_id) AS total_photos,
            CASE WHEN COUNT(rp.photo_id) > 0 THEN 1 ELSE 0 END AS has_photo
        FROM dbo.ssi_PieceFlagRecords pfr
        INNER JOIN dbo.ssi_Products p ON p.product_id = pfr.product_id
        INNER JOIN dbo.ssi_PartNumbers pn ON pn.pn_id = p.pn_id
        LEFT JOIN dbo.ssi_Inspections i ON i.inspection_id = pfr.inspection_id
        LEFT JOIN dbo.ssi_BusinessUnits bu ON bu.bu_id = COALESCE(i.bu_id, pn.bu_id)
        OUTER APPLY (
            SELECT TOP (1) ip.point_name
            FROM dbo.ssi_InspectionResults ir
            INNER JOIN dbo.ssi_InspectionPoints ip
                ON ip.inspection_point_id = ir.inspection_point_id
            WHERE ir.inspection_id = pfr.inspection_id
            ORDER BY ir.result_id DESC
        ) point
        LEFT JOIN dbo.ssi_Users u ON u.user_id = i.user_id
        LEFT JOIN dbo.ssi_FailModes fm ON fm.fail_mode_id = pfr.fail_mode_id
        LEFT JOIN dbo.ssi_RejectionPhotos rp ON rp.inspection_id = pfr.inspection_id
        WHERE CAST(pfr.created_at AS DATE) BETWEEN ? AND ?
        {bu_filter}
        GROUP BY
            pfr.flag_id, pfr.inspection_id, pfr.created_at,
            i.started_at, point.point_name, pfr.comment,
            p.workOrder, p.volvoSerialNumber, p.frameSN, p.fpcaSN,
            pn.ssiPN, pn.volvoProductNumber, COALESCE(i.bu_id, pn.bu_id), bu.bu_name,
            u.name, fm.fail_code, fm.description
        ORDER BY pfr.created_at DESC, pfr.flag_id DESC
    """
    try:
        conn = get_conn()
        cursor = conn.cursor()
        cursor.execute(sql, start_date, end_date)
        rows = _rows_to_dicts(cursor)
        conn.close()
        return {"data": rows}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/piece-flags/{flag_id}/photos", dependencies=[Depends(verify)])
def piece_flag_photos(flag_id: int):
    """All rejection evidence for the exact inspection attached to this flag."""
    if flag_id <= 0:
        raise HTTPException(status_code=400, detail="Invalid flag ID")
    conn = get_conn()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT rp.photo_id, rp.photo_data, rp.taken_at
            FROM dbo.ssi_PieceFlagRecords pfr
            INNER JOIN dbo.ssi_RejectionPhotos rp
                ON rp.inspection_id = pfr.inspection_id
            WHERE pfr.flag_id = ?
            ORDER BY rp.taken_at, rp.photo_id
        """, flag_id)
        photos = []
        for row in cursor.fetchall():
            photos.append({
                "photo_id": int(row[0]),
                "photo_b64": base64.b64encode(bytes(row[1])).decode("ascii") if row[1] is not None else None,
                "taken_at": row[2].isoformat() if row[2] else None,
            })
        return {"data": photos}
    finally:
        conn.close()


# ══════════════════════════════════════════════════════════════════════════════
# ASISTENCIA DIARIA MANUAL — Grilla de presentes/ausentes
# ══════════════════════════════════════════════════════════════════════════════

class AttendanceDailyRecord(BaseModel):
    employee_id: int
    date:        str
    turno:       str
    status:      str   # present / absent / leave / sick
    shift:       str   # full / partial / overtime / none
    hours:       float


class AttendanceDailyBulk(BaseModel):
    records: list[AttendanceDailyRecord]


def _infer_shift(hours: float, turno: str, status: str) -> str:
    if status in ("absent", "Ausente") or hours == 0:
        return "none"
    full_h = 11.0 if turno == "B" else 12.0
    if hours >= full_h:
        return "full"
    if hours >= 8:
        return "overtime"
    return "partial"


@app.get("/attendance/daily", dependencies=[Depends(verify)])
def get_attendance_daily(date: str, turno: str | None = None):
    try:
        conn = get_conn(); c = conn.cursor()

        # 1. Employees
        emp_params: list = []
        turno_clause = ""
        if turno:
            turno_clause = " AND turno = ?"
            emp_params.append(turno)
        c.execute(
            f"SELECT id, name, turno, department, barcode_id FROM ssi_production_employee WHERE is_active = 1{turno_clause} ORDER BY turno, name",
            emp_params,
        )
        employees = _rows_to_dicts(c)

        # 2. Existing attendance records (fail-safe: table may not exist yet)
        att_map: dict = {}
        try:
            c.execute(
                """
                SELECT attendance_id, employee_id, status, total_hours
                FROM   ssi_Attendance
                WHERE  attendance_date = CAST(? AS DATE)
                  AND  check_in IS NULL
                """,
                date,
            )
            for row in _rows_to_dicts(c):
                att_map[row["employee_id"]] = row
        except Exception:
            pass  # table doesn't exist — return defaults

        conn.close()

        result = []
        for e in employees:
            turno_val = e["turno"]
            default_h = 11.0 if turno_val == "B" else 12.0
            saved     = att_map.get(e["id"])
            status    = saved["status"] if saved else "present"
            hours     = float(saved["total_hours"]) if saved and saved["total_hours"] is not None else (0.0 if status == "absent" else default_h)
            result.append({
                "id":            saved["attendance_id"] if saved else None,
                "employee_id":   e["id"],
                "employee_name": e["name"],
                "turno":         turno_val,
                "date":          date,
                "status":        status,
                "shift":         _infer_shift(hours, turno_val, status),
                "hours":         str(hours),
                "recorded_at":   None,
            })
        return result
    except Exception as e:
        tb = traceback.format_exc(); print(tb)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/attendance/daily", dependencies=[Depends(verify)])
def save_attendance_daily(body: AttendanceDailyBulk):
    try:
        conn = get_conn(); c = conn.cursor()
        saved = 0
        for r in body.records:
            h = 0.0 if r.status in ("absent",) else r.hours
            c.execute("""
                MERGE ssi_Attendance AS target
                USING (SELECT ? AS employee_id, CAST(? AS DATE) AS attendance_date) AS src
                ON  target.employee_id    = src.employee_id
                AND target.attendance_date = src.attendance_date
                AND target.check_in IS NULL
                WHEN MATCHED THEN
                    UPDATE SET status = ?, total_hours = ?, regular_hours = ?
                WHEN NOT MATCHED THEN
                    INSERT (employee_id, attendance_date, turno, status, total_hours, regular_hours, overtime_hours)
                    VALUES (?, CAST(? AS DATE), ?, ?, ?, ?, 0);
            """,
            r.employee_id, r.date,
            r.status, h, h,
            r.employee_id, r.date, r.turno, r.status, h, h,
            )
            saved += 1
        conn.commit(); conn.close()
        return {"saved": saved}
    except Exception as e:
        tb = traceback.format_exc(); print(tb)
        raise HTTPException(status_code=500, detail=str(e))


# ══════════════════════════════════════════════════════════════════════════════
# ASISTENCIA — Check-In / Check-Out / Horas Extras
# ══════════════════════════════════════════════════════════════════════════════

class CheckInBody(BaseModel):
    barcode_id:    str
    check_in_time: str | None = None   # ISO datetime, defaults to now

class CheckOutBody(BaseModel):
    barcode_id:     str
    check_out_time: str | None = None  # ISO datetime, defaults to now

class OvertimeBody(BaseModel):
    employee_id:   int
    overtime_date: str   # YYYY-MM-DD

class AttendanceRecordsBody(BaseModel):
    start_date:  str
    end_date:    str
    turno:       str | None = None
    department:  str | None = None
    employee_id: int | None = None


def _rows_to_dicts(cursor) -> list[dict]:
    if cursor.description is None:
        return []
    cols = [d[0] for d in cursor.description]
    rows = []
    for row in cursor.fetchall():
        r = dict(zip(cols, row))
        for k, v in r.items():
            if hasattr(v, "isoformat"):
                r[k] = v.isoformat()
        rows.append(r)
    return rows


@app.post("/attendance/check-in", dependencies=[Depends(verify)])
def attendance_check_in(body: CheckInBody):
    from datetime import datetime
    try:
        conn      = get_conn()
        cursor    = conn.cursor()
        check_time = body.check_in_time or datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        cursor.execute("EXEC sp_RegisterCheckIn ?, ?", body.barcode_id, check_time)
        result = _rows_to_dicts(cursor)
        conn.commit()
        conn.close()
        return {"success": True, "data": result[0] if result else {}}
    except Exception as e:
        tb = traceback.format_exc()
        print(tb)
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/attendance/check-out", dependencies=[Depends(verify)])
def attendance_check_out(body: CheckOutBody):
    from datetime import datetime
    try:
        conn      = get_conn()
        cursor    = conn.cursor()
        check_time = body.check_out_time or datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        cursor.execute("EXEC sp_RegisterCheckOut ?, ?", body.barcode_id, check_time)
        result = _rows_to_dicts(cursor)
        conn.commit()
        conn.close()
        return {"success": True, "data": result[0] if result else {}}
    except Exception as e:
        tb = traceback.format_exc()
        print(tb)
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/attendance/overtime", dependencies=[Depends(verify)])
def attendance_overtime(body: OvertimeBody):
    try:
        conn   = get_conn()
        cursor = conn.cursor()
        cursor.execute("EXEC sp_RegisterOvertime ?, ?", body.employee_id, body.overtime_date)
        result = _rows_to_dicts(cursor)
        conn.commit()
        conn.close()
        return {"success": True, "data": result[0] if result else {}}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/attendance/today-status", dependencies=[Depends(verify)])
def attendance_today_status(barcode_id: str):
    try:
        conn   = get_conn()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT a.attendance_id, a.attendance_date, a.check_in, a.check_out,
                   a.turno, a.regular_hours, a.overtime_hours, a.total_hours, a.status,
                   e.name AS employee_name, e.barcode_id, e.department
            FROM ssi_Attendance a
            INNER JOIN ssi_production_employee e ON a.employee_id = e.id
            WHERE e.barcode_id = ? AND a.attendance_date = CAST(GETDATE() AS DATE)
        """, barcode_id)
        rows = _rows_to_dicts(cursor)
        if rows:
            conn.close()
            return {"found": True, **rows[0]}
        cursor.execute(
            "SELECT id, name, department, turno FROM ssi_production_employee WHERE barcode_id = ? AND is_active = 1",
            barcode_id,
        )
        emp_rows = _rows_to_dicts(cursor)
        conn.close()
        return {"found": False, "employee": emp_rows[0] if emp_rows else None}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/attendance/records", dependencies=[Depends(verify)])
def attendance_records(body: AttendanceRecordsBody):
    try:
        conn   = get_conn()
        cursor = conn.cursor()
        cursor.execute(
            "EXEC sp_GetAttendanceSummary ?, ?, ?, ?, ?",
            body.start_date, body.end_date, body.turno, body.department, body.employee_id,
        )
        rows = _rows_to_dicts(cursor)
        conn.close()
        return {"data": rows, "total": len(rows)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/attendance/kpis", dependencies=[Depends(verify)])
def attendance_kpis(body: AttendanceRecordsBody):
    try:
        conn = get_conn()
        c    = conn.cursor()
        c.execute("""
            SELECT COUNT(*) FROM ssi_Attendance a
            INNER JOIN ssi_production_employee e ON a.employee_id = e.id
            WHERE a.attendance_date = CAST(GETDATE() AS DATE) AND a.status IN ('Presente','Retardo')
        """)
        present_today = c.fetchone()[0]
        filters = ["a.attendance_date BETWEEN ? AND ?"]
        params  = [body.start_date, body.end_date]
        if body.turno:     filters.append("a.turno = ?");      params.append(body.turno)
        if body.department: filters.append("e.department = ?"); params.append(body.department)
        where = " AND ".join(filters)
        c.execute(f"SELECT COUNT(*) FROM ssi_Attendance a INNER JOIN ssi_production_employee e ON a.employee_id=e.id WHERE a.status='Ausente' AND {where}", params)
        total_absences = c.fetchone()[0]
        c.execute(f"SELECT COUNT(*) FROM ssi_Attendance a INNER JOIN ssi_production_employee e ON a.employee_id=e.id WHERE a.status='Retardo' AND {where}", params)
        total_delays = c.fetchone()[0]
        c.execute(f"SELECT SUM(ISNULL(a.regular_hours,0)), SUM(ISNULL(a.overtime_hours,0)), SUM(a.total_hours) FROM ssi_Attendance a INNER JOIN ssi_production_employee e ON a.employee_id=e.id WHERE {where}", params)
        row = c.fetchone()
        conn.close()
        return {"present_today": present_today, "total_absences": total_absences,
                "total_delays": total_delays, "total_regular_hours": float(row[0] or 0),
                "total_overtime_hours": float(row[1] or 0), "grand_total_hours": float(row[2] or 0)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/attendance/employees", dependencies=[Depends(verify)])
def attendance_employees(department: str | None = None, include_inactive: bool = False):
    try:
        conn   = get_conn()
        cursor = conn.cursor()
        sql    = "SELECT id, barcode_id, name, department, turno, is_active, created_at FROM ssi_production_employee WHERE 1=1"
        params: list = []
        if not include_inactive:
            sql += " AND is_active = 1"
        if department:
            sql += " AND department = ?"
            params.append(department)
        sql += " ORDER BY name"
        cursor.execute(sql, params)
        rows = _rows_to_dicts(cursor)
        conn.close()
        return {"data": rows}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class EmployeeCreateBody(BaseModel):
    name:       str
    department: str
    turno:      str
    barcode_id: str | None = None


class EmployeeUpdateBody(BaseModel):
    name:       str | None = None
    department: str | None = None
    turno:      str | None = None
    barcode_id: str | None = None


@app.post("/attendance/employees", dependencies=[Depends(verify)])
def create_employee(body: EmployeeCreateBody):
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute(
            "INSERT INTO ssi_production_employee (name, department, turno, barcode_id, is_active, created_at) VALUES (?, ?, ?, ?, 1, GETDATE())",
            body.name, body.department, body.turno, body.barcode_id,
        )
        c.execute("SELECT SCOPE_IDENTITY()")
        new_id = int(c.fetchone()[0])
        conn.commit()
        c.execute("SELECT id, barcode_id, name, department, turno, is_active, created_at FROM ssi_production_employee WHERE id = ?", new_id)
        rows = _rows_to_dicts(c)
        conn.close()
        return rows[0] if rows else {}
    except Exception as e:
        tb = traceback.format_exc(); print(tb)
        raise HTTPException(status_code=400, detail=str(e))


@app.patch("/attendance/employees/{employee_id}", dependencies=[Depends(verify)])
def update_employee(employee_id: int, body: EmployeeUpdateBody):
    sets: list[str] = []
    params: list    = []
    if body.name       is not None: sets.append("name = ?");       params.append(body.name)
    if body.department is not None: sets.append("department = ?"); params.append(body.department)
    if body.turno      is not None: sets.append("turno = ?");      params.append(body.turno)
    if body.barcode_id is not None: sets.append("barcode_id = ?"); params.append(body.barcode_id)
    if not sets:
        raise HTTPException(status_code=400, detail="No fields to update")
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute(f"UPDATE ssi_production_employee SET {', '.join(sets)} WHERE id = ?", params + [employee_id])
        conn.commit()
        c.execute("SELECT id, barcode_id, name, department, turno, is_active, created_at FROM ssi_production_employee WHERE id = ?", employee_id)
        rows = _rows_to_dicts(c)
        conn.close()
        if not rows:
            raise HTTPException(status_code=404, detail="Employee not found")
        return rows[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/attendance/employees/{employee_id}", dependencies=[Depends(verify)])
def deactivate_employee(employee_id: int):
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute("UPDATE ssi_production_employee SET is_active = 0 WHERE id = ?", employee_id)
        conn.commit()
        c.execute("SELECT id, barcode_id, name, department, turno, is_active, created_at FROM ssi_production_employee WHERE id = ?", employee_id)
        rows = _rows_to_dicts(c)
        conn.close()
        if not rows:
            raise HTTPException(status_code=404, detail="Employee not found")
        return rows[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/attendance/employees/{employee_id}/reactivate", dependencies=[Depends(verify)])
def reactivate_employee(employee_id: int):
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute("UPDATE ssi_production_employee SET is_active = 1 WHERE id = ?", employee_id)
        conn.commit()
        c.execute("SELECT id, barcode_id, name, department, turno, is_active, created_at FROM ssi_production_employee WHERE id = ?", employee_id)
        rows = _rows_to_dicts(c)
        conn.close()
        if not rows:
            raise HTTPException(status_code=404, detail="Employee not found")
        return rows[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    
# ══════════════════════════════════════════════════════════════════════════════
# LEY SILLA NOM-036 — Chair Control
# ══════════════════════════════════════════════════════════════════════════════

class ChairKpisBody(BaseModel):
    start_date: str
    end_date:   str
    turno:      str | None = None
    department: str | None = None

class ChairBreaksBody(BaseModel):
    start_date: str
    end_date:   str
    turno:      str | None = None
    department: str | None = None
    search:     str | None = None
    page:       int        = 1
    page_size:  int        = 20
    order_by:   str        = "check_in"
    order_dir:  str        = "DESC"


def _chair_where(body):
    filters = ["cu.check_out IS NOT NULL", "CAST(cu.check_in AS DATE) BETWEEN ? AND ?"]
    params  = [body.start_date, body.end_date]
    if body.turno:      filters.append("e.turno = ?");      params.append(body.turno)
    if body.department: filters.append("e.department = ?"); params.append(body.department)
    return " AND ".join(filters), params


@app.post("/chairs/kpis", dependencies=[Depends(verify)])
def chairs_kpis(body: ChairKpisBody):
    try:
        conn  = get_conn(); c = conn.cursor()
        where, params = _chair_where(body)
        c.execute("SELECT COUNT(*) FROM ssi_ChairUsage WHERE CAST(check_in AS DATE) = CAST(GETDATE() AS DATE)")
        today_breaks = c.fetchone()[0]
        c.execute(f"SELECT COUNT(*) FROM ssi_ChairUsage cu INNER JOIN ssi_production_employee e ON cu.employee_id=e.id WHERE {where}", params)
        total_breaks = c.fetchone()[0]
        c.execute(f"SELECT AVG(CAST(DATEDIFF(MINUTE,cu.check_in,cu.check_out) AS FLOAT)) FROM ssi_ChairUsage cu INNER JOIN ssi_production_employee e ON cu.employee_id=e.id WHERE {where}", params)
        avg_min = c.fetchone()[0] or 0
        c.execute("SELECT COUNT(*) FROM ssi_ChairUsage WHERE check_out IS NULL")
        active_now = c.fetchone()[0]
        c.execute(f"SELECT cu.released_by, COUNT(*) AS total, CAST(COUNT(*)*100.0/SUM(COUNT(*)) OVER() AS DECIMAL(5,2)) AS percentage FROM ssi_ChairUsage cu INNER JOIN ssi_production_employee e ON cu.employee_id=e.id WHERE {where} GROUP BY cu.released_by", params)
        released = _rows_to_dicts(c)
        conn.close()
        auto_pct   = next((r["percentage"] for r in released if r["released_by"] == "Auto"),   0)
        manual_pct = next((r["percentage"] for r in released if r["released_by"] == "Manual"), 0)
        return {"today_breaks": today_breaks, "total_breaks": total_breaks,
                "avg_duration_min": round(avg_min, 1), "active_now": active_now,
                "auto_pct": float(auto_pct), "manual_pct": float(manual_pct),
                "compliance_pct": 0, "released_by_breakdown": released}
    except Exception as e:
        tb = traceback.format_exc(); print(tb)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/chairs/breaks", dependencies=[Depends(verify)])
def chairs_breaks(body: ChairBreaksBody):
    ALLOWED = {"check_in","check_out","employee_name","barcode_id",
               "turno","chair_number","duration_min","released_by","break_date"}
    order_by  = body.order_by if body.order_by in ALLOWED else "check_in"
    order_dir = "ASC" if body.order_dir.upper() == "ASC" else "DESC"
    base: list[str] = ["cu.check_out IS NOT NULL", "CAST(cu.check_in AS DATE) BETWEEN ? AND ?"]
    params: list = [body.start_date, body.end_date]
    if body.turno:      base.append("e.turno = ?");      params.append(body.turno)
    if body.department: base.append("e.department = ?"); params.append(body.department)
    if body.search:
        base.append("(e.name LIKE ? OR e.barcode_id LIKE ?)")
        params.extend([f"%{body.search}%", f"%{body.search}%"])
    where = " AND ".join(base)
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute(f"SELECT COUNT(*) FROM ssi_ChairUsage cu INNER JOIN ssi_production_employee e ON cu.employee_id=e.id WHERE {where}", params)
        total  = c.fetchone()[0]
        offset = (body.page - 1) * body.page_size
        c.execute(f"""
            SELECT e.barcode_id, e.name AS employee_name, e.turno, e.department,
                   cu.chair_number, cu.check_in, cu.check_out,
                   DATEDIFF(MINUTE,cu.check_in,cu.check_out) AS duration_min,
                   cu.released_by, CAST(cu.check_in AS DATE) AS break_date
            FROM ssi_ChairUsage cu INNER JOIN ssi_production_employee e ON cu.employee_id=e.id
            WHERE {where} ORDER BY {order_by} {order_dir}
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
        """, params + [offset, body.page_size])
        rows = _rows_to_dicts(c); conn.close()
        return {"total": total, "page": body.page, "page_size": body.page_size,
                "pages": max(1, -(-total // body.page_size)), "results": rows}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/chairs/daily-chart", dependencies=[Depends(verify)])
def chairs_daily_chart(body: ChairKpisBody):
    where, params = _chair_where(body)
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute(f"""
            SELECT CAST(cu.check_in AS DATE) AS break_date, COUNT(*) AS total_breaks,
                   AVG(CAST(DATEDIFF(MINUTE,cu.check_in,cu.check_out) AS FLOAT)) AS avg_duration
            FROM ssi_ChairUsage cu INNER JOIN ssi_production_employee e ON cu.employee_id=e.id
            WHERE {where} GROUP BY CAST(cu.check_in AS DATE) ORDER BY break_date
        """, params)
        rows = _rows_to_dicts(c); conn.close()
        for r in rows: r["avg_duration"] = round(r.get("avg_duration") or 0, 1)
        return {"data": rows}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/chairs/turno-chart", dependencies=[Depends(verify)])
def chairs_turno_chart(body: ChairKpisBody):
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute("""
            SELECT e.turno, COUNT(*) AS total FROM ssi_ChairUsage cu
            INNER JOIN ssi_production_employee e ON cu.employee_id=e.id
            WHERE cu.check_out IS NOT NULL AND CAST(cu.check_in AS DATE) BETWEEN ? AND ?
            GROUP BY e.turno
        """, body.start_date, body.end_date)
        rows = _rows_to_dicts(c); conn.close()
        return {"data": rows}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ══════════════════════════════════════════════════════════════════════════════
# CATÁLOGO DE FALLAS — Estructura BU → Puntos de Inspección → Modos de Falla
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/catalog/structure", dependencies=[Depends(verify)])
def catalog_structure():
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute("""
            SELECT
                bu.bu_id,
                bu.bu_name,
                ip.inspection_point_id,
                ip.point_name,
                ip.sequence_order,
                fm.fail_mode_id,
                fm.fail_code,
                fm.description  AS fm_description
            FROM ssi_BusinessUnits bu
            LEFT JOIN ssi_InspectionPoints ip
                ON  ip.bu_id     = bu.bu_id
                AND ip.is_active = 1
            LEFT JOIN ssi_InspectionPointFailModes ipfm
                ON  ipfm.inspection_point_id = ip.inspection_point_id
            LEFT JOIN ssi_FailModes fm
                ON  fm.fail_mode_id = ipfm.fail_mode_id
                AND fm.is_active    = 1
            ORDER BY bu.bu_id, ip.sequence_order, ip.inspection_point_id, fm.fail_mode_id
        """)
        rows = _rows_to_dicts(c); conn.close()
        return {"data": rows}
    except Exception as e:
        tb = traceback.format_exc(); print(tb)
        raise HTTPException(status_code=500, detail=str(e))


# ══════════════════════════════════════════════════════════════════════════════
# QWALL SETTINGS — Configuration CRUD
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/settings/schema-inspect", dependencies=[Depends(verify)])
def settings_schema_inspect():
    tables = ["ssi_Users", "ssi_PartNumbers", "ssi_InspectionPoints", "ssi_FailModes", "ssi_SystemConfig", "ssi_Roles", "ssi_BusinessUnits"]
    result = {}
    try:
        conn = get_conn(); c = conn.cursor()
        for tbl in tables:
            c.execute(f"SELECT TOP 0 * FROM {tbl}")
            result[tbl] = [d[0] for d in c.description]
        conn.close()
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class UserCreateBody(BaseModel):
    name:          str
    barcode_id:    str
    password_hash: str
    role_id:       int

class UserUpdateBody(BaseModel):
    name:          str | None = None
    barcode_id:    str | None = None
    password_hash: str | None = None
    role_id:       int | None = None
    is_active:     int | None = None

class PartNumberCreateBody(BaseModel):
    ssiPN:             str
    volvoProductNumber: str
    bu_id:             int

class PartNumberUpdateBody(BaseModel):
    ssiPN:             str | None = None
    volvoProductNumber: str | None = None
    bu_id:             int | None = None

class InspectionPointCreateBody(BaseModel):
    point_name:     str
    bu_id:          int
    sequence_order: int

class InspectionPointUpdateBody(BaseModel):
    point_name:     str | None = None
    bu_id:          int | None = None
    sequence_order: int | None = None
    is_active:      int | None = None

class FailModeCreateBody(BaseModel):
    fail_code:   str
    description: str

class FailModeUpdateBody(BaseModel):
    fail_code:   str | None = None
    description: str | None = None
    is_active:   int | None = None

class AssignPointsBody(BaseModel):
    point_ids: list[int]

class SystemConfigUpdateBody(BaseModel):
    value: str


# ── Business Units & Roles (read-only, for dropdowns) ─────────────────────────

@app.get("/settings/business-units", dependencies=[Depends(verify)])
def settings_business_units():
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute("SELECT bu_id, bu_name FROM ssi_BusinessUnits ORDER BY bu_name")
        rows = _rows_to_dicts(c); conn.close()
        return {"data": rows}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/settings/qwall-roles", dependencies=[Depends(verify)])
def settings_qwall_roles():
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute("SELECT role_id, role_name FROM ssi_Roles ORDER BY role_name")
        rows = _rows_to_dicts(c); conn.close()
        return {"data": rows}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Users (no BU filter — inspectors work globally) ───────────────────────────

_USER_SELECT = """
    SELECT u.user_id, u.name, u.barcode_id, u.role_id, r.role_name, u.is_active, u.created_at
    FROM ssi_Users u
    LEFT JOIN ssi_Roles r ON u.role_id = r.role_id
"""


@app.get("/settings/users", dependencies=[Depends(verify)])
def settings_users():
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute(_USER_SELECT + " ORDER BY u.name")
        rows = _rows_to_dicts(c); conn.close()
        return {"data": rows}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/settings/users", dependencies=[Depends(verify)])
def settings_create_user(body: UserCreateBody):
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute(
            """
            INSERT INTO ssi_Users (name, barcode_id, password_hash, role_id, is_active, created_at)
            OUTPUT INSERTED.user_id
            VALUES (?, ?, HASHBYTES('SHA2_256', ?), ?, 1, GETDATE())
            """,
            body.name, body.barcode_id, body.password_hash, body.role_id,
        )
        row = c.fetchone()
        new_id = int(row[0]) if row else None
        conn.commit()
        if new_id is None:
            conn.close()
            raise HTTPException(status_code=500, detail="INSERT did not return a user_id")
        c.execute(_USER_SELECT + " WHERE u.user_id = ?", new_id)
        rows = _rows_to_dicts(c); conn.close()
        return rows[0] if rows else {}
    except HTTPException:
        raise
    except Exception as e:
        tb = traceback.format_exc(); print(tb)
        raise HTTPException(status_code=500, detail=str(e))


@app.patch("/settings/users/{user_id}", dependencies=[Depends(verify)])
def settings_update_user(user_id: int, body: UserUpdateBody):
    sets: list[str] = []; params: list = []
    if body.name          is not None: sets.append("name = ?");                            params.append(body.name)
    if body.barcode_id    is not None: sets.append("barcode_id = ?");                    params.append(body.barcode_id)
    if body.password_hash is not None: sets.append("password_hash = HASHBYTES('SHA2_256', ?)"); params.append(body.password_hash)
    if body.role_id       is not None: sets.append("role_id = ?");                       params.append(body.role_id)
    if body.is_active     is not None: sets.append("is_active = ?");                     params.append(body.is_active)
    if not sets:
        raise HTTPException(status_code=400, detail="No fields to update")
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute(f"UPDATE ssi_Users SET {', '.join(sets)} WHERE user_id = ?", params + [user_id])
        conn.commit()
        c.execute(_USER_SELECT + " WHERE u.user_id = ?", user_id)
        rows = _rows_to_dicts(c); conn.close()
        if not rows:
            raise HTTPException(status_code=404, detail="User not found")
        return rows[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/settings/users/{user_id}", dependencies=[Depends(verify)])
def settings_deactivate_user(user_id: int):
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute("UPDATE ssi_Users SET is_active = 0 WHERE user_id = ?", user_id)
        conn.commit()
        c.execute(_USER_SELECT + " WHERE u.user_id = ?", user_id)
        rows = _rows_to_dicts(c); conn.close()
        if not rows:
            raise HTTPException(status_code=404, detail="User not found")
        return rows[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Part Numbers ───────────────────────────────────────────────────────────────

_PN_SELECT = """
    SELECT pn.pn_id, pn.ssiPN, pn.volvoProductNumber, pn.bu_id, bu.bu_name
    FROM ssi_PartNumbers pn
    INNER JOIN ssi_BusinessUnits bu ON pn.bu_id = bu.bu_id
"""


@app.get("/settings/part-numbers", dependencies=[Depends(verify)])
def settings_part_numbers(bu_id: int | None = None):
    sql = _PN_SELECT
    params: list = []
    if bu_id is not None:
        sql += " WHERE pn.bu_id = ?"
        params.append(bu_id)
    sql += " ORDER BY bu.bu_name, pn.ssiPN"
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute(sql, params)
        rows = _rows_to_dicts(c); conn.close()
        return {"data": rows}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/settings/part-numbers", dependencies=[Depends(verify)])
def settings_create_part_number(body: PartNumberCreateBody):
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute(
            """
            INSERT INTO ssi_PartNumbers (ssiPN, volvoProductNumber, bu_id)
            OUTPUT INSERTED.pn_id
            VALUES (?, ?, ?)
            """,
            body.ssiPN, body.volvoProductNumber, body.bu_id,
        )
        row = c.fetchone()
        new_id = int(row[0]) if row else None
        conn.commit()
        if new_id is None:
            conn.close(); raise HTTPException(status_code=500, detail="INSERT did not return id")
        c.execute(_PN_SELECT + " WHERE pn.pn_id = ?", new_id)
        rows = _rows_to_dicts(c); conn.close()
        return rows[0] if rows else {}
    except HTTPException:
        raise
    except Exception as e:
        tb = traceback.format_exc(); print(tb)
        raise HTTPException(status_code=500, detail=str(e))


@app.patch("/settings/part-numbers/{pn_id}", dependencies=[Depends(verify)])
def settings_update_part_number(pn_id: int, body: PartNumberUpdateBody):
    sets: list[str] = []; params: list = []
    if body.ssiPN              is not None: sets.append("ssiPN = ?");              params.append(body.ssiPN)
    if body.volvoProductNumber is not None: sets.append("volvoProductNumber = ?"); params.append(body.volvoProductNumber)
    if body.bu_id              is not None: sets.append("bu_id = ?");              params.append(body.bu_id)
    if not sets:
        raise HTTPException(status_code=400, detail="No fields to update")
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute(f"UPDATE ssi_PartNumbers SET {', '.join(sets)} WHERE pn_id = ?", params + [pn_id])
        conn.commit()
        c.execute(_PN_SELECT + " WHERE pn.pn_id = ?", pn_id)
        rows = _rows_to_dicts(c); conn.close()
        if not rows:
            raise HTTPException(status_code=404, detail="Part number not found")
        return rows[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/settings/part-numbers/{pn_id}", dependencies=[Depends(verify)])
def settings_delete_part_number(pn_id: int):
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute(_PN_SELECT + " WHERE pn.pn_id = ?", pn_id)
        rows = _rows_to_dicts(c)
        if not rows:
            conn.close()
            raise HTTPException(status_code=404, detail="Part number not found")
        deleted = rows[0]
        c.execute("DELETE FROM ssi_PartNumbers WHERE pn_id = ?", pn_id)
        conn.commit(); conn.close()
        return deleted
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Inspection Points ──────────────────────────────────────────────────────────

_IP_SELECT = """
    SELECT
        ip.inspection_point_id,
        ip.point_name,
        ip.bu_id,
        bu.bu_name,
        ip.sequence_order,
        ip.is_active,
        ISNULL(
            STUFF((
                SELECT ', ' + fm2.fail_code
                FROM ssi_InspectionPointFailModes ipfm2
                INNER JOIN ssi_FailModes fm2 ON ipfm2.fail_mode_id = fm2.fail_mode_id
                WHERE ipfm2.inspection_point_id = ip.inspection_point_id
                FOR XML PATH(''), TYPE
            ).value('.', 'NVARCHAR(MAX)'), 1, 2, ''), ''
        ) AS fail_modes_list
    FROM ssi_InspectionPoints ip
    INNER JOIN ssi_BusinessUnits bu ON ip.bu_id = bu.bu_id
"""


@app.get("/settings/inspection-points", dependencies=[Depends(verify)])
def settings_inspection_points(bu_id: int | None = None):
    sql = _IP_SELECT
    params: list = []
    if bu_id is not None:
        sql += " WHERE ip.bu_id = ?"
        params.append(bu_id)
    sql += " ORDER BY ip.bu_id, ip.sequence_order"
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute(sql, params)
        rows = _rows_to_dicts(c); conn.close()
        return {"data": rows}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/settings/inspection-points", dependencies=[Depends(verify)])
def settings_create_inspection_point(body: InspectionPointCreateBody):
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute(
            """
            INSERT INTO ssi_InspectionPoints (point_name, bu_id, sequence_order, is_active)
            OUTPUT INSERTED.inspection_point_id
            VALUES (?, ?, ?, 1)
            """,
            body.point_name, body.bu_id, body.sequence_order,
        )
        row = c.fetchone()
        new_id = int(row[0]) if row else None
        conn.commit()
        if new_id is None:
            conn.close(); raise HTTPException(status_code=500, detail="INSERT did not return id")
        c.execute(_IP_SELECT + " WHERE ip.inspection_point_id = ?", new_id)
        rows = _rows_to_dicts(c); conn.close()
        return rows[0] if rows else {}
    except HTTPException:
        raise
    except Exception as e:
        tb = traceback.format_exc(); print(tb)
        raise HTTPException(status_code=500, detail=str(e))


@app.patch("/settings/inspection-points/{point_id}", dependencies=[Depends(verify)])
def settings_update_inspection_point(point_id: int, body: InspectionPointUpdateBody):
    sets: list[str] = []; params: list = []
    if body.point_name     is not None: sets.append("point_name = ?");     params.append(body.point_name)
    if body.bu_id          is not None: sets.append("bu_id = ?");          params.append(body.bu_id)
    if body.sequence_order is not None: sets.append("sequence_order = ?"); params.append(body.sequence_order)
    if body.is_active      is not None: sets.append("is_active = ?");      params.append(body.is_active)
    if not sets:
        raise HTTPException(status_code=400, detail="No fields to update")
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute(f"UPDATE ssi_InspectionPoints SET {', '.join(sets)} WHERE inspection_point_id = ?", params + [point_id])
        conn.commit()
        c.execute(_IP_SELECT + " WHERE ip.inspection_point_id = ?", point_id)
        rows = _rows_to_dicts(c); conn.close()
        if not rows:
            raise HTTPException(status_code=404, detail="Inspection point not found")
        return rows[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/settings/inspection-points/{point_id}", dependencies=[Depends(verify)])
def settings_deactivate_inspection_point(point_id: int):
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute("UPDATE ssi_InspectionPoints SET is_active = 0 WHERE inspection_point_id = ?", point_id)
        conn.commit()
        c.execute(_IP_SELECT + " WHERE ip.inspection_point_id = ?", point_id)
        rows = _rows_to_dicts(c); conn.close()
        if not rows:
            raise HTTPException(status_code=404, detail="Inspection point not found")
        return rows[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Fail Modes ─────────────────────────────────────────────────────────────────

_FM_ASSIGNED_SUBQUERY = """
    ISNULL(
        STUFF((
            SELECT ', ' + ip2.point_name
            FROM ssi_InspectionPointFailModes ipfm2
            INNER JOIN ssi_InspectionPoints ip2 ON ipfm2.inspection_point_id = ip2.inspection_point_id
            WHERE ipfm2.fail_mode_id = fm.fail_mode_id
            FOR XML PATH(''), TYPE
        ).value('.', 'NVARCHAR(MAX)'), 1, 2, ''), ''
    ) AS assigned_points
"""


@app.get("/settings/fail-modes", dependencies=[Depends(verify)])
def settings_fail_modes(bu_id: int | None = None, point_id: int | None = None):
    joins  = ""
    wheres = []
    params: list = []

    if bu_id is not None or point_id is not None:
        joins += " INNER JOIN ssi_InspectionPointFailModes ipfm ON fm.fail_mode_id = ipfm.fail_mode_id"
        if bu_id is not None:
            joins += " INNER JOIN ssi_InspectionPoints ip ON ipfm.inspection_point_id = ip.inspection_point_id"
            wheres.append("ip.bu_id = ?")
            params.append(bu_id)
        if point_id is not None:
            wheres.append("ipfm.inspection_point_id = ?")
            params.append(point_id)

    where_clause = ("WHERE " + " AND ".join(wheres)) if wheres else ""
    distinct     = "DISTINCT" if joins else ""

    sql = f"""
        SELECT {distinct}
            fm.fail_mode_id, fm.fail_code, fm.description, fm.is_active,
            {_FM_ASSIGNED_SUBQUERY}
        FROM ssi_FailModes fm
        {joins}
        {where_clause}
        ORDER BY fm.fail_code
    """
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute(sql, params)
        rows = _rows_to_dicts(c); conn.close()
        return {"data": rows}
    except Exception as e:
        tb = traceback.format_exc(); print(tb)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/settings/fail-modes", dependencies=[Depends(verify)])
def settings_create_fail_mode(body: FailModeCreateBody):
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute(
            """
            INSERT INTO ssi_FailModes (fail_code, description, is_active)
            OUTPUT INSERTED.fail_mode_id
            VALUES (?, ?, 1)
            """,
            body.fail_code, body.description,
        )
        row = c.fetchone()
        new_id = int(row[0]) if row else None
        conn.commit()
        if new_id is None:
            conn.close(); raise HTTPException(status_code=500, detail="INSERT did not return id")
        c.execute(
            "SELECT fail_mode_id, fail_code, description, is_active, '' AS assigned_points FROM ssi_FailModes WHERE fail_mode_id = ?",
            new_id,
        )
        rows = _rows_to_dicts(c); conn.close()
        return rows[0] if rows else {}
    except HTTPException:
        raise
    except Exception as e:
        tb = traceback.format_exc(); print(tb)
        raise HTTPException(status_code=500, detail=str(e))


@app.patch("/settings/fail-modes/{fail_mode_id}", dependencies=[Depends(verify)])
def settings_update_fail_mode(fail_mode_id: int, body: FailModeUpdateBody):
    sets: list[str] = []; params: list = []
    if body.fail_code   is not None: sets.append("fail_code = ?");   params.append(body.fail_code)
    if body.description is not None: sets.append("description = ?"); params.append(body.description)
    if body.is_active   is not None: sets.append("is_active = ?");   params.append(body.is_active)
    if not sets:
        raise HTTPException(status_code=400, detail="No fields to update")
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute(f"UPDATE ssi_FailModes SET {', '.join(sets)} WHERE fail_mode_id = ?", params + [fail_mode_id])
        conn.commit()
        c.execute(f"""
            SELECT fm.fail_mode_id, fm.fail_code, fm.description, fm.is_active,
                {_FM_ASSIGNED_SUBQUERY}
            FROM ssi_FailModes fm
            WHERE fm.fail_mode_id = ?
        """, fail_mode_id)
        rows = _rows_to_dicts(c); conn.close()
        if not rows:
            raise HTTPException(status_code=404, detail="Fail mode not found")
        return rows[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/settings/fail-modes/{fail_mode_id}", dependencies=[Depends(verify)])
def settings_deactivate_fail_mode(fail_mode_id: int):
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute("UPDATE ssi_FailModes SET is_active = 0 WHERE fail_mode_id = ?", fail_mode_id)
        conn.commit()
        c.execute(
            "SELECT fail_mode_id, fail_code, description, is_active, '' AS assigned_points FROM ssi_FailModes WHERE fail_mode_id = ?",
            fail_mode_id,
        )
        rows = _rows_to_dicts(c); conn.close()
        if not rows:
            raise HTTPException(status_code=404, detail="Fail mode not found")
        return rows[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/settings/fail-modes/{fail_mode_id}/assign-points", dependencies=[Depends(verify)])
def settings_assign_fail_mode_points(fail_mode_id: int, body: AssignPointsBody):
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute("DELETE FROM ssi_InspectionPointFailModes WHERE fail_mode_id = ?", fail_mode_id)
        for pid in body.point_ids:
            c.execute(
                "INSERT INTO ssi_InspectionPointFailModes (inspection_point_id, fail_mode_id) VALUES (?, ?)",
                pid, fail_mode_id,
            )
        conn.commit()
        conn.close()
        return {"success": True, "assigned": len(body.point_ids)}
    except Exception as e:
        tb = traceback.format_exc(); print(tb)
        raise HTTPException(status_code=500, detail=str(e))


# ── System Config ──────────────────────────────────────────────────────────────

@app.get("/settings/system-config", dependencies=[Depends(verify)])
def settings_system_config():
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute("SELECT config_key, config_value FROM ssi_SystemConfig ORDER BY config_key")
        rows = _rows_to_dicts(c); conn.close()
        return {"data": rows}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.patch("/settings/system-config/{config_key}", dependencies=[Depends(verify)])
def settings_update_system_config(config_key: str, body: SystemConfigUpdateBody):
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute(
            "UPDATE ssi_SystemConfig SET config_value = ? WHERE config_key = ?",
            body.value, config_key,
        )
        conn.commit()
        c.execute("SELECT config_key, config_value FROM ssi_SystemConfig WHERE config_key = ?", config_key)
        rows = _rows_to_dicts(c); conn.close()
        if not rows:
            raise HTTPException(status_code=404, detail="Config key not found")
        return rows[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Part Numbers Lookup (para formulario de reglas de escaneo) ────────────────

@app.get("/settings/part-numbers-lookup", dependencies=[Depends(verify)])
def settings_part_numbers_lookup():
    try:
        conn = get_conn(); c = conn.cursor()
        c.execute("""
            SELECT pn.pn_id, pn.ssiPN, pn.volvoProductNumber, pn.bu_id, bu.bu_name
            FROM ssi_PartNumbers pn
            LEFT JOIN ssi_BusinessUnits bu ON pn.bu_id = bu.bu_id
            ORDER BY pn.ssiPN
        """)
        rows = _rows_to_dicts(c); conn.close()
        return {"data": rows}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ══════════════════════════════════════════════════════════════════════════════
# COGP SCRAP OUTBOX — staging directo en CCS
# ══════════════════════════════════════════════════════════════════════════════

class ScrapOffenderStageBody(BaseModel):
    source_key: str
    week_start: str
    week_end: str
    business_unit: str
    workcenter: str
    part_no: str
    part_name: str = ""
    reason: str
    scrap_cost: str
    scrap_qty: int
    total_scrap_cost: str
    total_scrap_qty: int
    production_cost: str
    produced_qty: int
    cost_rate_pct: str
    pieces_rate_pct: str
    cost_target_pct: str
    pieces_target_pct: str
    cost_offender: bool
    pieces_offender: bool
    is_test: bool = False
    test_run_id: str | None = None


@app.post("/scrap-offenders/stage", dependencies=[Depends(verify)])
def stage_scrap_offender(body: ScrapOffenderStageBody):
    if len(body.source_key) != 64 or any(c not in "0123456789abcdef" for c in body.source_key):
        raise HTTPException(status_code=400, detail="source_key inválido")

    sql = """
        IF NOT EXISTS (
            SELECT 1
            FROM dbo.ssi_ScrapOffenderActions WITH (UPDLOCK, HOLDLOCK)
            WHERE SourceKey=?
        )
        INSERT INTO dbo.ssi_ScrapOffenderActions (
            SourceKey, WeekStart, WeekEnd, BusinessUnit, Workcenter,
            PartNo, PartName, ScrapReason, ScrapCost, ScrapQty,
            TotalScrapCost, TotalScrapQty, ProductionCost, ProducedQty,
            CostRatePct, PiecesRatePct, CostTargetPct, PiecesTargetPct,
            CostOffender, PiecesOffender, IsTest
        )
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """

    values = (
        body.source_key,
        body.week_start,
        body.week_end,
        body.business_unit,
        body.workcenter,
        body.part_no,
        body.part_name,
        body.reason,
        body.scrap_cost,
        body.scrap_qty,
        body.total_scrap_cost,
        body.total_scrap_qty,
        body.production_cost,
        body.produced_qty,
        body.cost_rate_pct,
        body.pieces_rate_pct,
        body.cost_target_pct,
        body.pieces_target_pct,
        int(body.cost_offender),
        int(body.pieces_offender),
        int(body.is_test),
    )

    try:
        conn = get_conn()
        cursor = conn.cursor()
        cursor.execute(sql, (body.source_key, *values))
        conn.commit()
        conn.close()
        return {"source_key": body.source_key, "processing_status": "pending"}
    except Exception as e:
        tb = traceback.format_exc()
        print(tb)
        raise HTTPException(status_code=500, detail=str(e))


# ══════════════════════════════════════════════════════════════════════════════
# MAINTENANCE OFFENDER OUTBOX — staging directo en CCS
# ══════════════════════════════════════════════════════════════════════════════

class MaintenanceOffenderStageBody(BaseModel):
    source_key: str
    week_start: str
    week_end: str
    equipment_id: str
    equipment_description: str = ""
    physical_area: str
    department: str = ""
    maintenance_hours: str
    work_request_count: int
    rank_no: int


@app.post("/maintenance-offenders/stage", dependencies=[Depends(verify)])
def stage_maintenance_offender(body: MaintenanceOffenderStageBody):
    if len(body.source_key) != 64 or any(c not in "0123456789abcdef" for c in body.source_key):
        raise HTTPException(status_code=400, detail="source_key inválido")
    if body.rank_no < 1 or body.rank_no > 3:
        raise HTTPException(status_code=400, detail="rank_no inválido")

    sql = """
        IF NOT EXISTS (
            SELECT 1
            FROM dbo.ssi_MaintenanceOffenderActions WITH (UPDLOCK, HOLDLOCK)
            WHERE SourceKey=?
        )
        INSERT INTO dbo.ssi_MaintenanceOffenderActions (
            SourceKey, WeekStart, WeekEnd, EquipmentId, EquipmentDescription,
            PhysicalArea, Department, MaintenanceHours, WorkRequestCount, RankNo
        )
        VALUES (?,?,?,?,?,?,?,?,?,?)
    """

    values = (
        body.source_key,
        body.week_start,
        body.week_end,
        body.equipment_id,
        body.equipment_description,
        body.physical_area,
        body.department,
        body.maintenance_hours,
        body.work_request_count,
        body.rank_no,
    )

    try:
        conn = get_conn()
        cursor = conn.cursor()
        cursor.execute(sql, (body.source_key, *values))
        conn.commit()
        conn.close()
        return {"source_key": body.source_key, "processing_status": "pending"}
    except Exception as e:
        tb = traceback.format_exc()
        print(tb)
        raise HTTPException(status_code=500, detail=str(e))

# ══════════════════════════════════════════════════════════════════════════════
# ACTION TRACKER — referencias abiertas para PlatformSSI
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/action-tracker/open-actions", dependencies=[Depends(verify)])
def action_tracker_open_actions(source: str = Query(...)):
    source = (source or "").strip().lower()
    if source not in {"scrap", "maintenance"}:
        raise HTTPException(status_code=400, detail="source debe ser scrap o maintenance")

    if source == "scrap":
        sql = """
            SELECT
                i.id AS item_id,
                i.codigo AS code,
                i.titulo AS title,
                e.nombre AS state,
                i.avance AS progress,
                i.fecha_fin AS due_date,
                o.BusinessUnit AS business_unit,
                o.Workcenter AS workcenter,
                o.ScrapReason AS reason,
                MIN(o.WeekStart) AS first_week_start,
                MAX(o.WeekEnd) AS last_week_end
            FROM dbo.ssi_ScrapOffenderActions o
            INNER JOIN dbo.ssi_AT_items i
                ON i.codigo = o.TrackerCode
            INNER JOIN dbo.ssi_AT_estados e
                ON e.id = i.estado_id
            WHERE o.ProcessingStatus = 'created'
              AND o.TrackerCode IS NOT NULL
              AND ISNULL(o.IsTest, 0) = 0
              AND ISNULL(e.es_cerrado, 0) = 0
              AND ISNULL(e.es_cancelado, 0) = 0
            GROUP BY
                i.id, i.codigo, i.titulo, e.nombre, i.avance, i.fecha_fin,
                o.BusinessUnit, o.Workcenter, o.ScrapReason
            ORDER BY MAX(o.WeekEnd) DESC, i.codigo
        """
    else:
        sql = """
            SELECT
                i.id AS item_id,
                i.codigo AS code,
                i.titulo AS title,
                e.nombre AS state,
                i.avance AS progress,
                i.fecha_fin AS due_date,
                o.EquipmentId AS equipment_id,
                MAX(o.EquipmentDescription) AS equipment_description,
                MAX(o.PhysicalArea) AS physical_area,
                MIN(o.WeekStart) AS first_week_start,
                MAX(o.WeekEnd) AS last_week_end
            FROM dbo.ssi_MaintenanceOffenderActions o
            INNER JOIN dbo.ssi_AT_items i
                ON i.codigo = o.TrackerCode
            INNER JOIN dbo.ssi_AT_estados e
                ON e.id = i.estado_id
            WHERE o.ProcessingStatus = 'created'
              AND o.TrackerCode IS NOT NULL
              AND ISNULL(e.es_cerrado, 0) = 0
              AND ISNULL(e.es_cancelado, 0) = 0
            GROUP BY
                i.id, i.codigo, i.titulo, e.nombre, i.avance, i.fecha_fin,
                o.EquipmentId
            ORDER BY MAX(o.WeekEnd) DESC, i.codigo
        """

    try:
        conn = get_conn()
        cursor = conn.cursor()
        cursor.execute(sql)
        columns = [col[0] for col in cursor.description]
        rows = []
        for raw in cursor.fetchall():
            row = dict(zip(columns, raw))
            for key, value in list(row.items()):
                if hasattr(value, "isoformat"):
                    row[key] = value.isoformat()
            row["source"] = source
            row["url"] = f"http://pac-kingdel10:8000/items/{row['item_id']}"
            rows.append(row)
        conn.close()
        return {"data": rows}
    except Exception as e:
        tb = traceback.format_exc()
        print(tb)
        raise HTTPException(status_code=500, detail=str(e))




# ══════════════════════════════════════════════════════════════════════════════
# Q-WALL LOT SAMPLING — all settings and the GL-QA 02 matrix live in CCS.
# ══════════════════════════════════════════════════════════════════════════════

class LotModelBody(BaseModel):
    pn_id: int
    lot_size: int


class LotConfigurationBody(BaseModel):
    mode: str
    general_lot_size: int | None = None
    inspection_index: str
    enabled: bool
    models: list[LotModelBody] = []


def _lot_config_row(c, bu_id: int):
    c.execute("""
        SELECT setting_id, bu_id, mode, general_lot_size, inspection_index, enabled
        FROM dbo.ssi_QWallLotSettings WHERE bu_id = ?
    """, bu_id)
    rows = _rows_to_dicts(c)
    if not rows:
        return None
    row = rows[0]
    c.execute("""
        SELECT pn_id, lot_size FROM dbo.ssi_QWallLotModelSettings
        WHERE setting_id = ? ORDER BY pn_id
    """, row['setting_id'])
    row['models'] = _rows_to_dicts(c)
    row['enabled'] = bool(row['enabled'])
    del row['setting_id']
    return row


@app.get('/settings/lot-sampling/matrix', dependencies=[Depends(verify)])
def settings_lot_sampling_matrix():
    try:
        conn = get_conn()
        try:
            c = conn.cursor()
            c.execute("""
                SELECT lot_min, lot_max, inspection_index, sample_size
                FROM dbo.ssi_QWallSamplingMatrix ORDER BY lot_min, matrix_id
            """)
            return {'data': _rows_to_dicts(c)}
        finally:
            conn.close()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get('/settings/lot-sampling/configurations', dependencies=[Depends(verify)])
def settings_all_lot_configurations():
    """One read for the all-BU model table in Q-Wall Settings."""
    conn = None
    try:
        conn = get_conn()
        c = conn.cursor()
        c.execute("""
            SELECT s.setting_id, s.bu_id, s.mode, s.general_lot_size,
                   s.inspection_index, s.enabled, m.pn_id, m.lot_size
            FROM dbo.ssi_QWallLotSettings AS s
            LEFT JOIN dbo.ssi_QWallLotModelSettings AS m ON m.setting_id = s.setting_id
            ORDER BY s.bu_id, m.pn_id
        """)
        result = {}
        for row in _rows_to_dicts(c):
            bu_id = row['bu_id']
            if bu_id not in result:
                result[bu_id] = {
                    'bu_id': bu_id, 'mode': row['mode'],
                    'general_lot_size': row['general_lot_size'],
                    'inspection_index': row['inspection_index'],
                    'enabled': bool(row['enabled']), 'models': [],
                }
            if row['pn_id'] is not None:
                result[bu_id]['models'].append({'pn_id': row['pn_id'], 'lot_size': row['lot_size']})
        return {'data': list(result.values())}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        if conn:
            conn.close()


@app.get('/settings/lot-sampling/{bu_id}', dependencies=[Depends(verify)])
def settings_lot_configuration(bu_id: int):
    try:
        conn = get_conn()
        try:
            return {'data': _lot_config_row(conn.cursor(), bu_id)}
        finally:
            conn.close()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.put('/settings/lot-sampling/{bu_id}', dependencies=[Depends(verify)])
def settings_save_lot_configuration(bu_id: int, body: LotConfigurationBody):
    if bu_id <= 0 or body.mode not in ('GENERAL', 'BY_MODEL'):
        raise HTTPException(status_code=400, detail='BU o modo inválido.')
    models = {model.pn_id: model.lot_size for model in body.models}
    if body.mode == 'BY_MODEL' and len(models) != len(body.models):
        raise HTTPException(status_code=400, detail='Hay modelos duplicados.')
    if body.mode == 'GENERAL':
        if body.general_lot_size is None or body.general_lot_size < 2:
            raise HTTPException(status_code=400, detail='Cantidad general de lote inválida.')
        sizes = [body.general_lot_size]
        models = {}
    else:
        if not models or any(pn_id <= 0 or size < 2 for pn_id, size in models.items()):
            raise HTTPException(status_code=400, detail='Configura tamaños válidos por modelo.')
        sizes = list(models.values())

    conn = None
    try:
        conn = get_conn()
        c = conn.cursor()
        c.execute('SELECT 1 FROM dbo.ssi_BusinessUnits WHERE bu_id = ?', bu_id)
        if not c.fetchone():
            raise HTTPException(status_code=400, detail='Business Unit desconocida.')
        c.execute('SELECT 1 FROM dbo.ssi_QWallSamplingMatrix WHERE inspection_index = ?', body.inspection_index)
        if not c.fetchone():
            raise HTTPException(status_code=400, detail='Índice de inspección inválido.')
        for size in sizes:
            c.execute("""
                SELECT 1 FROM dbo.ssi_QWallSamplingMatrix
                WHERE inspection_index = ? AND lot_min <= ?
                AND (lot_max >= ? OR lot_max IS NULL)
            """, body.inspection_index, size, size)
            if not c.fetchone():
                raise HTTPException(status_code=400, detail=f'Lote {size} fuera de la matriz GL-QA 02.')
        if body.mode == 'BY_MODEL':
            c.execute('SELECT pn_id FROM dbo.ssi_PartNumbers WHERE bu_id = ?', bu_id)
            valid_ids = {int(row[0]) for row in c.fetchall()}
            if not set(models).issubset(valid_ids) or (body.enabled and set(models) != valid_ids):
                raise HTTPException(status_code=400, detail='Configura todos los modelos del BU antes de activar.')

        c.execute('SELECT setting_id FROM dbo.ssi_QWallLotSettings WITH (UPDLOCK, HOLDLOCK) WHERE bu_id = ?', bu_id)
        existing = c.fetchone()
        if existing:
            setting_id = int(existing[0])
            c.execute("""
                UPDATE dbo.ssi_QWallLotSettings
                SET mode = ?, general_lot_size = ?, inspection_index = ?, enabled = ?, updated_at = SYSUTCDATETIME()
                WHERE setting_id = ?
            """, body.mode, body.general_lot_size if body.mode == 'GENERAL' else None,
                body.inspection_index, body.enabled, setting_id)
        else:
            c.execute("""
                INSERT INTO dbo.ssi_QWallLotSettings
                    (bu_id, mode, general_lot_size, inspection_index, enabled)
                OUTPUT INSERTED.setting_id VALUES (?, ?, ?, ?, ?)
            """, bu_id, body.mode, body.general_lot_size if body.mode == 'GENERAL' else None,
                body.inspection_index, body.enabled)
            setting_id = int(c.fetchone()[0])
        c.execute('DELETE FROM dbo.ssi_QWallLotModelSettings WHERE setting_id = ?', setting_id)
        for pn_id, size in models.items():
            c.execute("""
                INSERT INTO dbo.ssi_QWallLotModelSettings (setting_id, pn_id, lot_size)
                VALUES (?, ?, ?)
            """, setting_id, pn_id, size)
        conn.commit()
        return {'data': _lot_config_row(c, bu_id)}
    except HTTPException:
        if conn:
            conn.rollback()
        raise
    except Exception as exc:
        if conn:
            conn.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        if conn:
            conn.close()


# PackAndShip CCS reporting: read-only queries, never authorize or modify packing.
from datetime import date as _pas_date, timedelta as _pas_timedelta
from fastapi import APIRouter as _PaSRouter

pack_and_ship_router = _PaSRouter(prefix="/pack-and-ship", tags=["Pack and Ship"])

def _pas_dates(start_date: _pas_date, end_date: _pas_date):
    if end_date < start_date or (end_date - start_date).days > 366:
        raise HTTPException(status_code=422, detail="Invalid date range (maximum 366 days)")
    return start_date.isoformat(), (end_date + _pas_timedelta(days=1)).isoformat()

def _pas_bu_filter(bu_id: str | None, expression: str) -> tuple[str, tuple[int, ...]]:
    """A parameterized multi-BU filter; no selection includes every client."""
    if not bu_id:
        return "", ()
    values = bu_id.split(",")
    if len(values) > 30 or any(not v.strip().isdigit() or int(v.strip()) <= 0 for v in values):
        raise HTTPException(status_code=422, detail="bu_id must contain 1 to 30 positive IDs")
    ids = tuple(sorted(set(int(v.strip()) for v in values)))
    return f" AND {expression} IN ({', '.join('?' for _ in ids)})", ids


# A pallet has no stored BU column. Use its latest verified Q-Wall inspection
# for populated pallets, falling back to the pallet configuration for empty ones.
_PAS_CONTAINER_BU_APPLY = """
        OUTER APPLY (
          SELECT TOP (1) COALESCE(ins.bu_id, scanned_pn.bu_id) AS bu_id
          FROM dbo.ssi_PaS_ContainerLevels bl
          JOIN dbo.ssi_PaS_ContainerPieces bp ON bp.container_level_id=bl.container_level_id
          JOIN dbo.ssi_Products product ON product.product_id=bp.product_id
          JOIN dbo.ssi_PartNumbers scanned_pn ON scanned_pn.pn_id=product.pn_id
          LEFT JOIN dbo.ssi_Inspections ins ON ins.inspection_id=bp.verified_inspection_id
          WHERE bl.container_id=c.container_id
          ORDER BY bp.scanned_at DESC, bp.container_piece_id DESC
        ) scanned_bu
"""


def _pas_fetch(sql: str, params: tuple):
    conn = None
    try:
        conn = get_conn()
        cursor = conn.cursor()
        cursor.execute(sql, *params)
        columns = [column[0] for column in cursor.description]
        result = []
        for row in cursor.fetchall():
            record = {}
            for col, value in zip(columns, row):
                record[col] = value.isoformat() if hasattr(value, "isoformat") else value
            result.append(record)
        return {"data": result}
    except pyodbc.Error:
        raise HTTPException(status_code=502, detail="CCS reporting query unavailable")
    finally:
        if conn is not None:
            conn.close()

@pack_and_ship_router.get("/pallets", dependencies=[Depends(verify)])
def pas_pallets(start_date: _pas_date, end_date: _pas_date, limit: int = Query(500, ge=1, le=2000), bu_id: str | None = None, offset: int = 0):
    if offset < 0:
        raise HTTPException(status_code=422, detail="offset must be nonnegative")
    """Pallet creation cohort in UTC, with frozen level capacity and actual counts."""
    start, stop = _pas_dates(start_date, end_date)
    bu_filter, bu_params = _pas_bu_filter(bu_id, "COALESCE(scanned_bu.bu_id, pn.bu_id)")
    sql = f"""
        SELECT c.container_id, c.container_code, c.configuration_id, c.status,
            c.created_at, c.closed_at, u.name AS created_by,
            pn.ssiPN AS part_number, COALESCE(scanned_bu.bu_id, pn.bu_id) AS bu_id, bu.bu_name AS business_unit,
            COALESCE(cap.required_pieces, 0) AS required_pieces,
            COALESCE(qty.packed_pieces, 0) AS packed_pieces
        FROM dbo.ssi_PaS_Containers c
        LEFT JOIN dbo.ssi_PaS_Users u ON u.user_id=c.created_by_user_id
        LEFT JOIN dbo.ssi_PaS_PalletConfigurations cfg ON cfg.configuration_id=c.configuration_id
        LEFT JOIN dbo.ssi_PartNumbers pn ON pn.pn_id=cfg.pn_id
        {_PAS_CONTAINER_BU_APPLY}
        LEFT JOIN dbo.ssi_BusinessUnits bu ON bu.bu_id=COALESCE(scanned_bu.bu_id, pn.bu_id)
        OUTER APPLY (
          SELECT SUM(l.required_pieces) AS required_pieces
          FROM dbo.ssi_PaS_ContainerLevels l WHERE l.container_id=c.container_id
        ) cap
        OUTER APPLY (
          SELECT COUNT_BIG(*) AS packed_pieces
          FROM dbo.ssi_PaS_ContainerLevels l
          JOIN dbo.ssi_PaS_ContainerPieces p ON p.container_level_id=l.container_level_id
          WHERE l.container_id=c.container_id
        ) qty
        WHERE c.created_at >= ? AND c.created_at < ? {bu_filter}
        ORDER BY c.created_at DESC, c.container_id DESC
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
    """
    return _pas_fetch(sql, (start, stop, *bu_params, offset, limit))

@pack_and_ship_router.get("/pieces", dependencies=[Depends(verify)])
def pas_pieces(start_date: _pas_date, end_date: _pas_date, limit: int = Query(500, ge=1, le=2000), bu_id: str | None = None, offset: int = 0):
    if offset < 0:
        raise HTTPException(status_code=422, detail="offset must be nonnegative")
    """Piece scan cohort in UTC; only successfully inserted pieces count."""
    start, stop = _pas_dates(start_date, end_date)
    bu_filter, bu_params = _pas_bu_filter(bu_id, "COALESCE(i.bu_id, pn.bu_id)")
    sql = f"""
        SELECT p.container_piece_id, p.product_id, p.verified_inspection_id,
            p.scanned_at, u.name AS scanned_by, c.container_code, c.status AS container_status,
            l.level_number, q.frameSN AS serial_ssi, q.fpcaSN AS serial_client,
            pn.ssiPN AS part_number, COALESCE(i.bu_id, pn.bu_id) AS bu_id, bu.bu_name AS business_unit
        FROM dbo.ssi_PaS_ContainerPieces p
        JOIN dbo.ssi_PaS_ContainerLevels l ON l.container_level_id=p.container_level_id
        JOIN dbo.ssi_PaS_Containers c ON c.container_id=l.container_id
        JOIN dbo.ssi_Products q ON q.product_id=p.product_id
        JOIN dbo.ssi_PartNumbers pn ON pn.pn_id=q.pn_id
        LEFT JOIN dbo.ssi_Inspections i ON i.inspection_id=p.verified_inspection_id
        LEFT JOIN dbo.ssi_BusinessUnits bu ON bu.bu_id=COALESCE(i.bu_id, pn.bu_id)
        LEFT JOIN dbo.ssi_PaS_Users u ON u.user_id=p.scanned_by_user_id
        WHERE p.scanned_at >= ? AND p.scanned_at < ? {bu_filter}
        ORDER BY p.scanned_at DESC, p.container_piece_id DESC
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
    """
    return _pas_fetch(sql, (start, stop, *bu_params, offset, limit))

@pack_and_ship_router.get("/incidents", dependencies=[Depends(verify)])
def pas_incidents(start_date: _pas_date, end_date: _pas_date, limit: int = Query(500, ge=1, le=2000), bu_id: str | None = None, offset: int = 0):
    if offset < 0:
        raise HTTPException(status_code=422, detail="offset must be nonnegative")
    """One row per rejection event, including multiple events for one blocking rejection."""
    start, stop = _pas_dates(start_date, end_date)
    bu_filter, bu_params = _pas_bu_filter(bu_id, "COALESCE(scanned_bu.bu_id, pn.bu_id)")
    sql = f"""
        SELECT e.event_id, e.event_token, e.rejection_id, e.detected_at,
            e.rejection_type, e.ssi_scan, e.client_scan, e.rejection_reason,
            c.container_code, c.container_id, COALESCE(scanned_bu.bu_id, pn.bu_id) AS bu_id, bu.bu_name AS business_unit,
            u.name AS detected_by,
            r.status AS approval_status, r.resolved_at
        FROM dbo.ssi_PaS_ScanRejectionEvents e
        JOIN dbo.ssi_PaS_Containers c ON c.container_id=e.container_id
        LEFT JOIN dbo.ssi_PaS_PalletConfigurations cfg ON cfg.configuration_id=c.configuration_id
        LEFT JOIN dbo.ssi_PartNumbers pn ON pn.pn_id=cfg.pn_id
        {_PAS_CONTAINER_BU_APPLY}
        LEFT JOIN dbo.ssi_BusinessUnits bu ON bu.bu_id=COALESCE(scanned_bu.bu_id, pn.bu_id)
        JOIN dbo.ssi_PaS_ScanRejections r ON r.rejection_id=e.rejection_id
        LEFT JOIN dbo.ssi_PaS_Users u ON u.user_id=e.detected_by_user_id
        WHERE e.detected_at >= ? AND e.detected_at < ? {bu_filter}
        ORDER BY e.detected_at DESC, e.event_id DESC
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
    """
    return _pas_fetch(sql, (start, stop, *bu_params, offset, limit))

@pack_and_ship_router.get("/kpis", dependencies=[Depends(verify)])
def pas_kpis(start_date: _pas_date, end_date: _pas_date, bu_id: str | None = None):
    """Each KPI has an explicit UTC period and metric cohort."""
    start, stop = _pas_dates(start_date, end_date)
    pallet_filter, pallet_ids = _pas_bu_filter(bu_id, "COALESCE(scanned_bu.bu_id, pn.bu_id)")
    piece_filter, piece_ids = _pas_bu_filter(bu_id, "COALESCE(i.bu_id, pn.bu_id)")
    container_apply = _PAS_CONTAINER_BU_APPLY if bu_id else ""
    sql = f"""
       SELECT
        (SELECT COUNT_BIG(*) FROM dbo.ssi_PaS_Containers c
         LEFT JOIN dbo.ssi_PaS_PalletConfigurations cfg ON cfg.configuration_id=c.configuration_id
         LEFT JOIN dbo.ssi_PartNumbers pn ON pn.pn_id=cfg.pn_id
         {container_apply}
         WHERE c.created_at >= ? AND c.created_at < ? {pallet_filter}) AS pallets_created,
        (SELECT COUNT_BIG(*) FROM dbo.ssi_PaS_Containers c
         LEFT JOIN dbo.ssi_PaS_PalletConfigurations cfg ON cfg.configuration_id=c.configuration_id
         LEFT JOIN dbo.ssi_PartNumbers pn ON pn.pn_id=cfg.pn_id
         {container_apply}
         WHERE c.closed_at >= ? AND c.closed_at < ? AND c.status='CLOSED'
           {pallet_filter}) AS pallets_closed,
        (SELECT COUNT_BIG(*) FROM dbo.ssi_PaS_ContainerPieces p
         JOIN dbo.ssi_Products q ON q.product_id=p.product_id
         JOIN dbo.ssi_PartNumbers pn ON pn.pn_id=q.pn_id
         LEFT JOIN dbo.ssi_Inspections i ON i.inspection_id=p.verified_inspection_id
         WHERE p.scanned_at >= ? AND p.scanned_at < ? {piece_filter}) AS pieces_packed,
        (SELECT COUNT_BIG(*) FROM dbo.ssi_PaS_ScanRejectionEvents e
         JOIN dbo.ssi_PaS_Containers c ON c.container_id=e.container_id
         LEFT JOIN dbo.ssi_PaS_PalletConfigurations cfg ON cfg.configuration_id=c.configuration_id
         LEFT JOIN dbo.ssi_PartNumbers pn ON pn.pn_id=cfg.pn_id
         {container_apply}
         WHERE e.detected_at >= ? AND e.detected_at < ? {pallet_filter}) AS incidents,
        (SELECT COUNT_BIG(*) FROM dbo.ssi_PaS_ScanRejections r
         JOIN dbo.ssi_PaS_Containers c ON c.container_id=r.container_id
         LEFT JOIN dbo.ssi_PaS_PalletConfigurations cfg ON cfg.configuration_id=c.configuration_id
         LEFT JOIN dbo.ssi_PartNumbers pn ON pn.pn_id=cfg.pn_id
         {container_apply}
         WHERE r.status='BLOCKED' {pallet_filter}) AS blocked_rejections_current
    """
    return _pas_fetch(sql, (start, stop, *pallet_ids,
                            start, stop, *pallet_ids,
                            start, stop, *piece_ids,
                            start, stop, *pallet_ids,
                            *pallet_ids))

# PackAndShip analytical cohorts: closed pallets are selected by CLOSED date
# (not by creation date), so daily counts and completion durations are complete.
@pack_and_ship_router.get("/closed-pallets", dependencies=[Depends(verify)])
def pas_closed_pallets(start_date: _pas_date, end_date: _pas_date, limit: int = Query(2000, ge=1, le=2000), bu_id: str | None = None, offset: int = 0):
    if offset < 0:
        raise HTTPException(status_code=422, detail="offset must be nonnegative")
    start, stop = _pas_dates(start_date, end_date)
    bu_filter, bu_params = _pas_bu_filter(bu_id, "COALESCE(scanned_bu.bu_id, pn.bu_id)")
    return _pas_fetch(f"""
        SELECT c.container_id, c.container_code, c.status,
          c.created_at, c.closed_at, u.name AS created_by,
          pn.ssiPN AS part_number, COALESCE(scanned_bu.bu_id, pn.bu_id) AS bu_id, bu.bu_name AS business_unit,
          DATEDIFF_BIG(SECOND,c.created_at,c.closed_at) AS fill_seconds,
          COALESCE(cap.required_pieces,0) AS required_pieces,
          COALESCE(qty.packed_pieces,0) AS packed_pieces
        FROM dbo.ssi_PaS_Containers c
        LEFT JOIN dbo.ssi_PaS_Users u ON u.user_id=c.created_by_user_id
        LEFT JOIN dbo.ssi_PaS_PalletConfigurations cfg ON cfg.configuration_id=c.configuration_id
        LEFT JOIN dbo.ssi_PartNumbers pn ON pn.pn_id=cfg.pn_id
        {_PAS_CONTAINER_BU_APPLY}
        LEFT JOIN dbo.ssi_BusinessUnits bu ON bu.bu_id=COALESCE(scanned_bu.bu_id, pn.bu_id)
        OUTER APPLY (
          SELECT SUM(l.required_pieces) AS required_pieces
          FROM dbo.ssi_PaS_ContainerLevels l WHERE l.container_id=c.container_id
        ) cap
        OUTER APPLY (
          SELECT COUNT_BIG(*) AS packed_pieces FROM dbo.ssi_PaS_ContainerPieces p
          JOIN dbo.ssi_PaS_ContainerLevels l ON l.container_level_id=p.container_level_id
          WHERE l.container_id=c.container_id
        ) qty
        WHERE c.status='CLOSED' AND c.closed_at >= ? AND c.closed_at < ?
          AND c.closed_at >= c.created_at {bu_filter}
        ORDER BY c.closed_at DESC,c.container_id DESC
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
    """, (start, stop, *bu_params, offset, limit))

@pack_and_ship_router.get("/trends", dependencies=[Depends(verify)])
def pas_trends(start_date: _pas_date, end_date: _pas_date, bu_id: str | None = None):
    start, stop = _pas_dates(start_date, end_date)
    bu_filter, bu_params = _pas_bu_filter(bu_id, "COALESCE(scanned_bu.bu_id, pn.bu_id)")
    container_apply = _PAS_CONTAINER_BU_APPLY if bu_id else ""
    return _pas_fetch(f"""
        SELECT CONVERT(varchar(10),CAST(c.closed_at AS date),23) AS date,
          COUNT_BIG(*) AS pallets_closed,
          CAST(AVG(CAST(DATEDIFF_BIG(SECOND,c.created_at,c.closed_at) AS FLOAT)) AS FLOAT)
            AS avg_fill_seconds,
          CAST(MIN(DATEDIFF_BIG(SECOND,c.created_at,c.closed_at)) AS BIGINT) AS min_fill_seconds,
          CAST(MAX(DATEDIFF_BIG(SECOND,c.created_at,c.closed_at)) AS BIGINT) AS max_fill_seconds
        FROM dbo.ssi_PaS_Containers c
        LEFT JOIN dbo.ssi_PaS_PalletConfigurations cfg ON cfg.configuration_id=c.configuration_id
        LEFT JOIN dbo.ssi_PartNumbers pn ON pn.pn_id=cfg.pn_id
        {container_apply}
        WHERE c.status='CLOSED' AND c.closed_at>=? AND c.closed_at<?
          AND c.closed_at>=c.created_at {bu_filter}
        GROUP BY CAST(c.closed_at AS date)
        ORDER BY date
    """,(start,stop,*bu_params))

@pack_and_ship_router.get("/pallets/{container_id}/pieces", dependencies=[Depends(verify)])
def pas_pallet_pieces(container_id: int, limit: int = Query(2000,ge=1,le=2000), offset: int = 0):
    if offset < 0:
        raise HTTPException(status_code=422, detail="offset must be nonnegative")
    return _pas_fetch("""
        SELECT p.container_piece_id,p.product_id,p.scanned_at,
          u.name AS scanned_by,l.level_number,
          q.frameSN AS serial_ssi,q.fpcaSN AS serial_client,
          pn.ssiPN AS part_number, COALESCE(i.bu_id, pn.bu_id) AS bu_id, bu.bu_name AS business_unit,
          c.container_code,c.status AS container_status
        FROM dbo.ssi_PaS_ContainerPieces p
        JOIN dbo.ssi_PaS_ContainerLevels l ON l.container_level_id=p.container_level_id
        JOIN dbo.ssi_PaS_Containers c ON c.container_id=l.container_id
        JOIN dbo.ssi_Products q ON q.product_id=p.product_id
        JOIN dbo.ssi_PartNumbers pn ON pn.pn_id=q.pn_id
        LEFT JOIN dbo.ssi_Inspections i ON i.inspection_id=p.verified_inspection_id
        LEFT JOIN dbo.ssi_BusinessUnits bu ON bu.bu_id=COALESCE(i.bu_id, pn.bu_id)
        LEFT JOIN dbo.ssi_PaS_Users u ON u.user_id=p.scanned_by_user_id
        WHERE c.container_id=?
        ORDER BY l.level_number,p.scanned_at,p.container_piece_id
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
    """,(container_id,offset,limit))

@pack_and_ship_router.get("/pieces/find", dependencies=[Depends(verify)])
def pas_find_piece(serial: str = Query(..., min_length=1, max_length=128), bu_id: str | None = None, offset: int = 0, limit: int = Query(100, ge=1, le=2000)):
    if offset < 0:
        raise HTTPException(status_code=422, detail="offset must be nonnegative")
    """Find the current pallet assignment of an SSI/client serial across all dates."""
    serial = serial.strip()
    if not serial:
        raise HTTPException(status_code=400, detail="serial cannot be empty")
    bu_filter, bu_params = _pas_bu_filter(bu_id, "COALESCE(i.bu_id, pn.bu_id)")
    return _pas_fetch(f"""
        SELECT p.container_piece_id, p.product_id, p.scanned_at,
          u.name AS scanned_by, c.container_id, c.container_code, c.status AS container_status,
          l.level_number, q.frameSN AS serial_ssi, q.fpcaSN AS serial_client,
          pn.ssiPN AS part_number, COALESCE(i.bu_id, pn.bu_id) AS bu_id, bu.bu_name AS business_unit
        FROM dbo.ssi_PaS_ContainerPieces p
        JOIN dbo.ssi_PaS_ContainerLevels l ON l.container_level_id=p.container_level_id
        JOIN dbo.ssi_PaS_Containers c ON c.container_id=l.container_id
        JOIN dbo.ssi_Products q ON q.product_id=p.product_id
        JOIN dbo.ssi_PartNumbers pn ON pn.pn_id=q.pn_id
        LEFT JOIN dbo.ssi_Inspections i ON i.inspection_id=p.verified_inspection_id
        LEFT JOIN dbo.ssi_BusinessUnits bu ON bu.bu_id=COALESCE(i.bu_id, pn.bu_id)
        LEFT JOIN dbo.ssi_PaS_Users u ON u.user_id=p.scanned_by_user_id
        WHERE (q.frameSN = ? OR q.fpcaSN = ?) {bu_filter}
        ORDER BY p.scanned_at DESC,p.container_piece_id DESC
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
    """, (serial, serial, *bu_params, offset, limit))


# Incremental, cursor-based feed: production incident alerts must never depend on a
# date window or the UI's 2,000-row limit. Read only; leaves CCS untouched.
@pack_and_ship_router.get("/incidents/alert-head", dependencies=[Depends(verify)])
def pas_incident_alert_head():
    return _pas_fetch("""
        SELECT COALESCE(MAX(event_id), 0) AS last_event_id
        FROM dbo.ssi_PaS_ScanRejectionEvents
    """, ())


@pack_and_ship_router.get("/incidents/approval-departments", dependencies=[Depends(verify)])
def pas_incident_approval_departments():
    """Return active department names from the CCS rejection approval configuration.

    CCS currently has three columns in order: department ID, name, active flag.
    Validate that shape before using any values; fail rather than guessing names.
    """
    rows = _pas_fetch("SELECT * FROM dbo.ssi_PaS_RejectionDepartments", ())["data"]
    departments = []
    for record in rows:
        values = list(record.values())
        if len(values) != 3 or not isinstance(values[1], str) or values[2] not in (0, 1, False, True):
            raise HTTPException(status_code=502, detail="Unexpected CCS rejection department schema")
        if bool(values[2]) and values[1].strip():
            departments.append({"name": values[1].strip()})
    return {"data": departments}


@pack_and_ship_router.get("/incidents/alert-feed", dependencies=[Depends(verify)])
def pas_incident_alert_feed(
    after_event_id: int = Query(..., ge=0),
    limit: int = Query(250, ge=1, le=500),
):
    return _pas_fetch("""
        SELECT TOP (?) e.event_id, e.event_token, e.rejection_id,
            e.detected_at, e.rejection_type, e.rejection_reason,
            e.ssi_scan, e.client_scan,
            e.container_id, c.container_code, u.name AS detected_by,
            r.status AS approval_status, r.resolved_at
        FROM dbo.ssi_PaS_ScanRejectionEvents e
        JOIN dbo.ssi_PaS_Containers c ON c.container_id=e.container_id
        JOIN dbo.ssi_PaS_ScanRejections r ON r.rejection_id=e.rejection_id
        LEFT JOIN dbo.ssi_PaS_Users u ON u.user_id=e.detected_by_user_id
        WHERE e.event_id > ?
        ORDER BY e.event_id ASC
    """, (limit, after_event_id))


# Router registration must follow all @pack_and_ship_router route declarations.

@pack_and_ship_router.get("/blocked", dependencies=[Depends(verify)])
def pas_blocked(limit: int = Query(2000, ge=1, le=2000), bu_id: str | None = None, offset: int = 0):
    if offset < 0:
        raise HTTPException(status_code=422, detail="offset must be nonnegative")
    """Current unresolved blocks, independent of any selected report date range."""
    bu_filter, bu_params = _pas_bu_filter(bu_id, "COALESCE(scanned_bu.bu_id, pn.bu_id)")
    return _pas_fetch(f"""
        SELECT r.rejection_id, r.container_id, c.container_code,
          r.rejection_type, r.ssi_scan, r.client_scan, r.rejection_reason,
          r.detected_at, r.status AS approval_status, r.resolved_at,
          COALESCE(scanned_bu.bu_id, pn.bu_id) AS bu_id, bu.bu_name AS business_unit,
          u.name AS detected_by
        FROM dbo.ssi_PaS_ScanRejections r
        JOIN dbo.ssi_PaS_Containers c ON c.container_id=r.container_id
        LEFT JOIN dbo.ssi_PaS_PalletConfigurations cfg ON cfg.configuration_id=c.configuration_id
        LEFT JOIN dbo.ssi_PartNumbers pn ON pn.pn_id=cfg.pn_id
        {_PAS_CONTAINER_BU_APPLY}
        LEFT JOIN dbo.ssi_BusinessUnits bu ON bu.bu_id=COALESCE(scanned_bu.bu_id, pn.bu_id)
        LEFT JOIN dbo.ssi_PaS_Users u ON u.user_id=r.detected_by_user_id
        WHERE r.status='BLOCKED' {bu_filter}
        ORDER BY r.detected_at DESC, r.rejection_id DESC
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
    """,(*bu_params,offset,limit))

app.include_router(pack_and_ship_router)
