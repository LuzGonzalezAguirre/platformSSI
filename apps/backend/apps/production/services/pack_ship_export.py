"""Build real XLSX reports, preserving serial numbers and untrusted text."""
from io import BytesIO
from datetime import datetime
from zoneinfo import ZoneInfo
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

PALLET = [
    ("container_code", "Pallet"), ("business_unit", "Cliente / BU"),
    ("part_number", "Número de parte"), ("status", "Estado"),
    ("packed_pieces", "Piezas empacadas"), ("required_pieces", "Piezas requeridas"),
    ("fill_seconds", "Tiempo de llenado (segundos)"), ("created_at", "Creado"),
    ("closed_at", "Cerrado"), ("created_by", "Operador"),
]
PIECE = [
    ("container_code", "Pallet"), ("business_unit", "Cliente / BU"),
    ("part_number", "Número de parte"), ("serial_ssi", "Serial SSI"),
    ("serial_client", "Serial cliente"), ("level_number", "Nivel"),
    ("scanned_by", "Operador"), ("scanned_at", "Escaneado"),
]
INCIDENT = [
    ("event_id", "Evento"), ("rejection_id", "Rechazo"), ("container_code", "Pallet"),
    ("business_unit", "Cliente / BU"), ("rejection_type", "Tipo"),
    ("rejection_reason", "Motivo"), ("approval_status", "Autorización"),
    ("ssi_scan", "Serial SSI"), ("client_scan", "Serial cliente"),
    ("detected_by", "Operador"), ("detected_at", "Detectado"), ("resolved_at", "Resuelto"),
]
KPI = [(key, label) for key, label in (
    ("pallets_created", "Pallets creados"), ("pallets_closed", "Pallets cerrados"),
    ("pieces_packed", "Piezas empacadas"), ("incidents", "Incidencias"),
    ("blocked_rejections_current", "Bloqueos actuales"),
)]
TREND = [
    ("date", "Fecha UTC"), ("pallets_closed", "Pallets cerrados"),
    ("avg_fill_seconds", "Promedio (segundos)"), ("min_fill_seconds", "Mínimo (segundos)"),
    ("max_fill_seconds", "Máximo (segundos)"),
]
SCHEMAS = {
    "pallets": ("Pallets", PALLET), "closed-pallets": ("Pallets cerrados", PALLET),
    "pieces": ("Piezas", PIECE), "incidents": ("Incidencias", INCIDENT),
    "blocked": ("Bloqueos actuales", INCIDENT), "kpis": ("KPIs", KPI),
    "trends": ("Tendencia diaria", TREND),
}


def matches_report(row, resource, search="", part_number="", operator="", status=""):
    if resource not in ("pallets", "pieces"):
        return True
    if part_number and row.get("part_number") != part_number:
        return False
    operator_key = "created_by" if resource == "pallets" else "scanned_by"
    if operator and row.get(operator_key) != operator:
        return False
    if resource == "pallets" and status and row.get("status") != status:
        return False
    keys = ("container_code", "created_by", "part_number") if resource == "pallets" else (
        "serial_ssi", "serial_client", "container_code", "part_number")
    return not search or any(search.lower() in str(row.get(k) or "").lower() for k in keys)


def _value(row, key):
    value = row.get(key)
    if key == "fill_seconds" and value is None and row.get("status") == "CLOSED":
        try:
            value = max(0, (datetime.fromisoformat(row["closed_at"]) -
                            datetime.fromisoformat(row["created_at"])).total_seconds())
        except (TypeError, KeyError, ValueError):
            pass
    if key.endswith("_at") and value:
        try:
            dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=ZoneInfo("UTC"))
            return dt.astimezone(ZoneInfo("America/Tijuana")).replace(tzinfo=None)
        except (TypeError, ValueError):
            pass
    return value


def build_workbook(sheets, metadata):
    wb = Workbook()
    wb.remove(wb.active)
    for name, columns, rows in [("Filtros", [("key", "Campo"), ("value", "Valor")],
                                  [{"key": k, "value": v} for k, v in metadata.items()]), *sheets]:
        ws = wb.create_sheet(name)
        ws.append([label for _, label in columns])
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="24537A")
        widths = [len(label) + 3 for _, label in columns]
        for row in rows:
            ws.append([_value(row, key) for key, _ in columns])
            for idx, cell in enumerate(ws[ws.max_row]):
                if isinstance(cell.value, str):
                    # Excel must not evaluate serials or operator-entered text as formulas.
                    cell.data_type = "s"
                if isinstance(cell.value, datetime):
                    cell.number_format = "yyyy-mm-dd hh:mm:ss"
                widths[idx] = min(60, max(widths[idx], len(str(cell.value or "")) + 2))
        for idx, width in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(idx)].width = min(60, max(12, width))
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
    result = BytesIO()
    wb.save(result)
    return result.getvalue()
