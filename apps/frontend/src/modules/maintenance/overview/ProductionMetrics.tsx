import { useState, useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { AlertTriangle, X } from "lucide-react";
import { MaintenanceKPIs, DashboardTarget } from "./types";

interface Props {
  kpis: MaintenanceKPIs | null;
  lang: string;
  showBUDetails?: boolean;
  getTarget: (metricKey: string) => DashboardTarget | undefined;
}

const NARROW_BREAKPOINT = 1150;

// MTTR: lower is better → verde si ≤ target
// MTBF: higher is better → verde si ≥ target
function metricColor(value: number | null, target: number, lowerBetter: boolean): string {
  if (value == null) return "var(--color-text-secondary)";
  if (lowerBetter) {
    return value <= target ? "#10b981" : value <= target * 1.5 ? "#f59e0b" : "#ef4444";
  }
  return value >= target ? "#10b981" : value >= target * 0.9 ? "#f59e0b" : "#ef4444";
}

function MetricCard({ label, value, unit = "hrs", accent = "#3b82f6", valueColor, tooltip, warn, onClick }: {
  label: string; value: number | null; unit?: string; accent?: string;
  valueColor?: string; tooltip?: string; warn?: boolean; onClick?: () => void;
}) {
  return (
    <div title={tooltip} role={onClick ? "button" : undefined} tabIndex={onClick ? 0 : undefined}
      aria-haspopup={onClick ? "dialog" : undefined}
      aria-label={onClick ? label + ": " + (value == null ? "—" : value.toFixed(2)) + " hrs" : undefined}
      onClick={onClick} onKeyDown={onClick ? (event) => {
        if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onClick(); }
      } : undefined}
      style={{ cursor: onClick ? "pointer" : undefined, background: "var(--color-bg)", border: "1px solid var(--color-border)", borderRadius: "var(--radius-md)", padding: "1rem", borderLeft: `3px solid ${accent}` }}>
      <div style={{ display: "flex", alignItems: "center", gap: "0.25rem", fontSize: "0.75rem", color: "var(--color-text-secondary)", marginBottom: "0.375rem" }}>
        {label}
        {warn && <AlertTriangle size={11} style={{ color: "#ef4444", flexShrink: 0 }} />}
      </div>
      <div style={{ fontSize: "1.5rem", fontWeight: 800, color: valueColor ?? "var(--color-text-primary)" }}>
        {value != null ? value.toFixed(2) : "—"}
        <span style={{ fontSize: "0.75rem", fontWeight: 500, color: "var(--color-text-secondary)", marginLeft: "0.25rem" }}>{unit}</span>
      </div>
    </div>
  );
}

export default function ProductionMetrics({ kpis, lang, getTarget, showBUDetails = false }: Props) {
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [narrow, setNarrow] = useState(window.innerWidth < NARROW_BREAKPOINT);
  useEffect(() => {
    const onResize = () => setNarrow(window.innerWidth < NARROW_BREAKPOINT);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  const planHours = kpis
    ? (kpis.operating_hours ?? 0) + (kpis.down_hours ?? 0)
    : null;

  const mttrTarget = getTarget("mttr")?.target_value ?? 2;
  const mtbfTarget = getTarget("mtbf")?.target_value ?? 40;

  const mttrColor = metricColor(kpis?.mttr_hours ?? null, mttrTarget, true);
  const mtbfColor = metricColor(kpis?.mtbf_hours ?? null, mtbfTarget, false);

  // Dos arrays separados a propósito: si el layout unificado de 8 columnas
  // no se lee bien, revertir es solo cambiar el render de abajo para volver
  // a dos grids (6 + 2) usando estos mismos arrays — no hace falta reescribir nada más.
  const mainItems = [
    { label: lang === "es" ? "Horas Operando" : "Operating Hours", value: kpis?.operating_hours ?? null, accent: "#10b981" },
    { label: lang === "es" ? "Horas de Paro"  : "Downtime Hours",  value: kpis?.down_hours  ?? null, accent: "#ef4444" },
    { label: lang === "es" ? "Horas Planeadas" : "Planned Hours",  value: planHours,                 accent: "#3b82f6" },
    { label: "Idle Hours",  value: kpis?.idle_hours   ?? null, accent: "#6b7280" },
    { label: lang === "es" ? (kpis?.mtbf_scope === "selected_bu" ? "WR Mantenimiento No Planeado (BU)" : "WR Mantenimiento No Planeado (Planta)") : (kpis?.mtbf_scope === "selected_bu" ? "Unplanned Maintenance WRs (BU)" : "Unplanned Maintenance WRs (Plant)"), value: kpis?.total_failures ?? null, unit: "", accent: "#8b5cf6" },
  ];

  const mtItems = [
    {
      label: "MTTR", value: kpis?.mttr_hours ?? null, accent: mttrColor, valueColor: mttrColor,
      tooltip: lang === "es" ? `Meta: ≤ ${mttrTarget} hrs` : `Target: ≤ ${mttrTarget} hrs`,
      warn: kpis?.mttr_hours != null && kpis.mttr_hours > mttrTarget,
    },
    {
      label: "MTBF", value: kpis?.mtbf_hours ?? null, accent: mtbfColor, valueColor: mtbfColor,
      tooltip: lang === "es"
        ? `${kpis?.mtbf_scope === "selected_bu" ? "BU seleccionadas" : "Global planta"}: ${(kpis?.mtbf_operating_hours ?? 0).toFixed(2)} hrs / ${kpis?.total_failures ?? 0} WR Unplanned Maintenance. Meta: ≥ ${mtbfTarget} hrs`
        : `${kpis?.mtbf_scope === "selected_bu" ? "Selected BUs" : "Plant-wide"}: ${(kpis?.mtbf_operating_hours ?? 0).toFixed(2)} hrs / ${kpis?.total_failures ?? 0} Unplanned Maintenance WRs. Target: ≥ ${mtbfTarget} hrs`,
    },
  ];

  const allItems = [...mainItems, ...mtItems];

  return (
    <div style={card}>
      <div style={sectionTitle}>
        {lang === "es" ? "Métricas de Producción" : "Production Metrics"}
      </div>

      {/* Una sola hilera de 7 (5 métricas + MTTR/MTBF) — colapsa a 4 columnas en pantallas angostas */}
      <div style={{ display: "grid", gridTemplateColumns: narrow ? "repeat(4, 1fr)" : "repeat(7, 1fr)", gap: "0.875rem" }}>
        {allItems.map((item) => (
          <MetricCard key={item.label} {...item} onClick={item.label === "MTBF" && showBUDetails && kpis ? () => setDetailsOpen(true) : undefined} />
        ))}
      </div>
      {detailsOpen && showBUDetails && kpis && (
        <MTBFDetailsModal kpis={kpis} lang={lang} onClose={() => setDetailsOpen(false)} />
      )}
    </div>
  );
}


function MTBFDetailsModal({ kpis, lang, onClose }: { kpis: MaintenanceKPIs; lang: string; onClose: () => void }) {
  const closeRef = useRef<HTMLButtonElement>(null);
  const closeCallback = useRef(onClose);
  closeCallback.current = onClose;
  useEffect(() => {
    const previousFocus = document.activeElement as HTMLElement | null;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeRef.current?.focus();
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") closeCallback.current();
      if (event.key === "Tab") { event.preventDefault(); closeRef.current?.focus(); }
    };
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("keydown", handleKey);
      document.body.style.overflow = previousOverflow;
      previousFocus?.focus();
    };
  }, []);

  return createPortal(
    <div onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}
      style={{ position: "fixed", inset: 0, zIndex: 2000, background: "rgba(15,23,42,0.68)", display: "flex", alignItems: "center", justifyContent: "center", padding: "1rem" }}>
      <section role="dialog" aria-modal="true" aria-labelledby="maintenance-mtbf-title"
        style={{ width: "min(720px, 100%)", maxHeight: "92vh", overflow: "auto", background: "var(--color-surface)", color: "var(--color-text-primary)", border: "1px solid var(--color-border)", borderRadius: "var(--radius-lg)", boxShadow: "0 24px 65px rgba(0,0,0,.3)" }}>
        <header style={{ padding: "1.1rem 1.4rem", display: "flex", alignItems: "center", justifyContent: "space-between", gap: "1rem", borderBottom: "1px solid var(--color-border)" }}>
          <h2 id="maintenance-mtbf-title" style={{ margin: 0, fontSize: "1.125rem" }}>{lang === "es" ? "MTBF por BU" : "MTBF by BU"}</h2>
          <button ref={closeRef} type="button" onClick={onClose} aria-label={lang === "es" ? "Cerrar" : "Close"} style={{ padding: "0.35rem", display: "grid", placeItems: "center", background: "transparent", border: "1px solid var(--color-border)", color: "var(--color-text-primary)", borderRadius: "var(--radius-md)", cursor: "pointer" }}><X size={20} /></button>
        </header>
        <div style={{ padding: "1.25rem 1.4rem", overflowX: "auto" }}>
          {!!kpis.mtbf_by_bu?.length ? (
            <>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.8125rem", textAlign: "right" }}>
            <thead>
              <tr style={{ color: "var(--color-text-secondary)" }}>
                <th scope="col" style={{ ...buCell, textAlign: "left" }}>BU</th>
                <th scope="col" style={buCell}>{lang === "es" ? "Horas operando" : "Operating Hours"}</th>
                <th scope="col" style={buCell}>Unplanned WR</th>
                <th scope="col" style={buCell}>MTBF (hrs)</th>
              </tr>
            </thead>
            <tbody>
              {(kpis.mtbf_by_bu ?? []).map((row) => (
                <tr key={row.bu}>
                  <th scope="row" style={{ ...buCell, textAlign: "left" }}>{BU_LABELS[row.bu] ?? row.bu}</th>
                  <td style={buCell}>{row.operating_hours.toFixed(2)}</td>
                  <td style={buCell}>{row.total_failures}</td>
                  <td style={buCell}>{row.mtbf_hours == null ? "—" : row.mtbf_hours.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {kpis.mtbf_scope === "plant" && <div style={{ marginTop: "0.5rem", fontSize: "0.75rem", color: "var(--color-text-secondary)" }}>
            {lang === "es" ? "El total de planta puede incluir WR sin BU asignada." : "Plant totals may include WRs without an assigned BU."}
          </div>}
            </>
          ) : <div style={{ textAlign: "center", color: "var(--color-text-secondary)", padding: "1rem" }}>{lang === "es" ? "Sin datos" : "No data"}</div>}
        </div>
      </section>
    </div>, document.body
  );
}

const BU_LABELS: Record<string, string> = { EATON: "Eaton", JOHN_DEERE: "John Deere", VOLVO: "Volvo", CUMMINS: "Cummins", TULC: "TULC", SPEED: "Speed", HARLEY_DAVIDSON: "Harley-Davidson" };
const buCell: React.CSSProperties = { padding: "0.5rem", borderBottom: "1px solid var(--color-border)" };

const card: React.CSSProperties = {
  background: "var(--color-surface)", border: "1px solid var(--color-border)",
  borderRadius: "var(--radius-lg)", padding: "1.25rem",
};
const sectionTitle: React.CSSProperties = {
  fontSize: "0.875rem", fontWeight: 700, color: "var(--color-text-primary)", marginBottom: "1rem",
};
