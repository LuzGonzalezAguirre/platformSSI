import { useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";
import type { MaintenanceKPIs, OEEData } from "./types";

export type MetricKey = "operating" | "down" | "planned" | "idle" | "wr" | "mttr" | "mtbf" | "availability" | "performance" | "quality" | "oee";
type Column = { key: string; en: string; es: string; unit?: string; integer?: boolean };
const col = (key: string, en: string, es: string, unit = " h", integer = false): Column => ({ key, en, es, unit, integer });
const operating = col("operating_hours", "Operating Hours", "Horas operando");
const down = col("down_hours", "Downtime Hours", "Horas de paro");
const planned = col("planned_hours", "Planned Hours", "Horas planeadas");
const wr = col("total_failures", "Unplanned WR", "WR no planeados", "", true);
const mtbf = col("mtbf_hours", "MTBF (hrs)", "MTBF (hrs)");
const plan = col("plan_hours", "Planned Hours", "Horas planeadas");
const availability = col("availability_pct", "Availability", "Disponibilidad", "%");
const performance = col("performance_pct", "Performance", "Rendimiento", "%");
const quality = col("quality_pct", "Quality", "Calidad", "%");
const oeePct = col("oee_pct", "OEE", "OEE", "%");
const columns: Record<MetricKey, Column[]> = {
  operating: [operating], down: [down], planned: [operating, down, planned],
  idle: [col("idle_hours", "Idle Hours", "Horas inactivas")], wr: [wr],
  mttr: [col("failure_hours", "Failure Hours", "Horas de falla"), col("down_events", "Down Events", "Eventos de paro", "", true), col("mttr_hours", "MTTR (hrs)", "MTTR (hrs)")],
  mtbf: [operating, wr, mtbf],
  availability: [operating, plan, availability],
  performance: [col("ideal_hours_total", "Ideal Hours", "Horas ideales"), operating, performance],
  quality: [col("good_qty", "Good Qty", "Piezas buenas", ""), col("scrap_qty", "Scrap Qty", "Scrap", ""), col("total_qty", "Total Qty", "Piezas totales", ""), quality],
  oee: [availability, performance, quality, oeePct],
};
const BU_LABELS: Record<string, string> = { EATON: "Eaton", JOHN_DEERE: "John Deere", VOLVO: "Volvo", CUMMINS: "Cummins", TULC: "TULC", SPEED: "Speed", HARLEY_DAVIDSON: "Harley-Davidson" };
const buCell: React.CSSProperties = { padding: "0.5rem", borderBottom: "1px solid var(--color-border)" };

export default function MetricDetailsModal({ metric, label, kpis, oee, lang, onClose }: { metric: MetricKey; label: string; kpis?: MaintenanceKPIs | null; oee?: OEEData | null; lang: string; onClose: () => void }) {
  const isOEE = ["availability", "performance", "quality", "oee"].includes(metric);
  const manual = isOEE && oee?.source === "manual";
  const rows = (manual ? [] : isOEE ? oee?.by_bu : metric === "mtbf" ? kpis?.mtbf_by_bu : kpis?.metrics_by_bu) ?? [];
  const cols = columns[metric];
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
      <section role="dialog" aria-modal="true" aria-labelledby="maintenance-metric-title"
        style={{ width: "min(720px, 100%)", maxHeight: "92vh", overflow: "auto", background: "var(--color-surface)", color: "var(--color-text-primary)", border: "1px solid var(--color-border)", borderRadius: "var(--radius-lg)", boxShadow: "0 24px 65px rgba(0,0,0,.3)" }}>
        <header style={{ padding: "1.1rem 1.4rem", display: "flex", alignItems: "center", justifyContent: "space-between", gap: "1rem", borderBottom: "1px solid var(--color-border)" }}>
          <h2 id="maintenance-metric-title" style={{ margin: 0, fontSize: "1.125rem" }}>{label} {lang === "es" ? "por BU" : "by BU"}</h2>
          <button ref={closeRef} type="button" onClick={onClose} aria-label={lang === "es" ? "Cerrar" : "Close"} style={{ padding: "0.35rem", display: "grid", placeItems: "center", background: "transparent", border: "1px solid var(--color-border)", color: "var(--color-text-primary)", borderRadius: "var(--radius-md)", cursor: "pointer" }}><X size={20} /></button>
        </header>
        <div style={{ padding: "1.25rem 1.4rem", overflowX: "auto" }}>

          {manual ? <div style={{ padding: "1rem", color: "var(--color-text-secondary)" }}>{lang === "es" ? "El indicador de planta fue capturado manualmente. No existe un desglose por BU para ese registro." : "The plant metric was entered manually. No BU breakdown exists for that record."}</div> : rows.length ? (
            <>
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.8125rem", textAlign: "right" }}>
                <thead><tr style={{ color: "var(--color-text-secondary)" }}>
                  <th scope="col" style={{ ...buCell, textAlign: "left" }}>BU</th>
                  {cols.map(c => <th key={c.key} scope="col" style={buCell}>{lang === "es" ? c.es : c.en}</th>)}
                </tr></thead>
                <tbody>{rows.map(row => <tr key={row.bu}>
                  <th scope="row" style={{ ...buCell, textAlign: "left" }}>{BU_LABELS[row.bu] ?? row.bu}</th>
                  {cols.map(c => {
                    const v = (row as unknown as Record<string, unknown>)[c.key];
                    return <td key={c.key} style={buCell}>{typeof v === "number" && Number.isFinite(v) ? v.toFixed(c.integer ? 0 : 2) + (c.unit ?? "") : "—"}</td>;
                  })}
                </tr>)}</tbody>
              </table>
              {(metric === "mtbf" || metric === "wr") && kpis?.mtbf_scope === "plant" && <div style={{ marginTop: "0.5rem", fontSize: "0.75rem", color: "var(--color-text-secondary)" }}>
                {lang === "es" ? "El total de planta puede incluir WR sin BU asignada." : "Plant totals may include WRs without an assigned BU."}
              </div>}
            </>
          ) : <div style={{ padding: "1rem", textAlign: "center", color: "var(--color-text-secondary)" }}>{lang === "es" ? "Sin datos" : "No data"}</div>}
        </div>
      </section>
    </div>, document.body
  );
}

