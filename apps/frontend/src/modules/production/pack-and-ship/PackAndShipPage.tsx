import { useCallback, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { AlertTriangle, Clock3, Download, PackageCheck, Search, X } from "lucide-react";
import {
  Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from "recharts";
import FilterBar from "../../../components/common/FilterBar";
import BUSelect from "../../../components/common/BUSelect";
import type { QWallBusinessUnit } from "../../quality/services/qwall.service";
import { useStandardFilters } from "../../../components/common/useStandardFilters";
import apiClient from "../../../services/api.client";
import "./pack-and-ship.css";

interface Kpis {
  pallets_created: number; pallets_closed: number; pieces_packed: number;
  incidents: number; blocked_rejections_current: number;
}
interface Pallet {
  container_id: number; container_code: string; status: string;
  created_at: string; closed_at: string | null; created_by: string | null;
  required_pieces: number; packed_pieces: number; fill_seconds?: number | null;
  part_number: string | null; bu_id?: number | null; business_unit?: string | null;
}
interface Piece {
  container_piece_id: number; container_code: string; part_number: string;
  serial_ssi: string | null; serial_client: string | null; level_number: number;
  scanned_by: string | null; scanned_at: string; bu_id?: number | null; business_unit?: string | null;
}
interface Incident {
  event_id: number; rejection_id: number; container_code: string; detected_at: string;
  rejection_type: string; rejection_reason: string; approval_status: string;
  ssi_scan: string; client_scan: string | null; detected_by: string | null;
  resolved_at: string | null; bu_id?: number | null; business_unit?: string | null;
}
interface Trend {
  date: string; pallets_closed: number; avg_fill_seconds: number;
  min_fill_seconds: number; max_fill_seconds: number;
}
type KpiKey = keyof Kpis;
type Dialog = { kind: "kpi"; key: KpiKey } | { kind: "pallet"; pallet: Pallet } | null;
type Group = "day" | "week" | "month";
const tz = "America/Tijuana";
const time = (date: string | null | undefined, locale: string) =>
  date ? new Date(date.endsWith("Z") ? date : date + "Z").toLocaleString(locale, {
    timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
  }) : "—";
const durationSeconds = (p: Pallet): number | null => {
  if (p.status !== "CLOSED" || !p.closed_at) return null;
  if (p.fill_seconds !== undefined && p.fill_seconds !== null) return Math.max(0, Number(p.fill_seconds));
  const diff = Date.parse(p.closed_at) - Date.parse(p.created_at);
  return Number.isFinite(diff) && diff >= 0 ? Math.round(diff / 1000) : null;
};
const duration = (seconds: number | null) => {
  if (seconds === null || !Number.isFinite(seconds)) return "—";
  const minutes = Math.round(seconds / 60);
  return minutes >= 1440 ? `${Math.floor(minutes / 1440)}d ${Math.floor(minutes % 1440 / 60)}h` :
    minutes >= 60 ? `${Math.floor(minutes / 60)}h ${minutes % 60}m` : `${minutes}m`;
};
const percent = (part: number, total: number) => total > 0 ? Math.min(100, Math.round(part * 100 / total)) : 0;
const rowsLimit = 2000;
const get = async <T,>(path: string, params: Record<string, unknown>, signal: AbortSignal): Promise<T[]> => {
  const response = await apiClient.get<{ data: T[] }>(`/production/pack-and-ship/${path}/`, { params, signal });
  return response.data.data;
};
const groupDate = (day: string, group: Group): string => {
  if (group === "month") return day.slice(0, 7);
  if (group === "week") {
    const date = new Date(day + "T12:00:00Z");
    const offset = (date.getUTCDay() + 6) % 7;
    date.setUTCDate(date.getUTCDate() - offset);
    return date.toISOString().slice(0, 10);
  }
  return day;
};
const aggregate = (rows: Trend[], group: Group) => {
  const buckets = new Map<string, { pallets: number; weighted: number }>();
  for (const r of rows) {
    const date = groupDate(r.date, group);
    const previous = buckets.get(date) || { pallets: 0, weighted: 0 };
    const pallets = Number(r.pallets_closed) || 0;
    previous.pallets += pallets;
    previous.weighted += pallets * Number(r.avg_fill_seconds || 0);
    buckets.set(date, previous);
  }
  return [...buckets].sort(([a], [b]) => a.localeCompare(b)).map(([date, item]) => ({
    date, count: item.pallets, hours: item.pallets ? +(item.weighted / item.pallets / 3600).toFixed(2) : 0,
  }));
};

export default function PackAndShipPage() {
  const { t, i18n } = useTranslation();
  const locale = i18n.language.startsWith("es") ? "es-MX" : "en-US";
  const { draft, setDraft, applied, apply } = useStandardFilters("last_7_days");
  const [buCatalog, setBuCatalog] = useState<QWallBusinessUnit[]>([]);
  const [buError, setBuError] = useState("");
  const [revision, setRevision] = useState(0);
  const [kpis, setKpis] = useState<Kpis | null>(null);
  const [pallets, setPallets] = useState<Pallet[]>([]);
  const [closedPallets, setClosedPallets] = useState<Pallet[]>([]);
  const [pieces, setPieces] = useState<Piece[]>([]);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [blocked, setBlocked] = useState<Incident[]>([]);
  const [trends, setTrends] = useState<Trend[]>([]);
  const [dialog, setDialog] = useState<Dialog>(null);
  const [palletPieces, setPalletPieces] = useState<Piece[]>([]);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState("");
  const [search, setSearch] = useState("");
  const [reportTab, setReportTab] = useState<"pallets" | "pieces">("pallets");
  const [serialLookup, setSerialLookup] = useState<Piece[] | null>(null);
  const [lookupLoading, setLookupLoading] = useState(false);
  const [lookupError, setLookupError] = useState("");
  const [status, setStatus] = useState("ALL");
  const [partNumber, setPartNumber] = useState("ALL");
  const [operator, setOperator] = useState("ALL");
  const [group, setGroup] = useState<Group>("day");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [truncated, setTruncated] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState("");
  const tr = (key: string) => t(`packAndShip.${key}`);
  const statusLabel = (value: string) => t(`packAndShip.status.${value}`, { defaultValue: value });
  const incidentType = (value: string) => t(`packAndShip.incidentTypes.${value}`, { defaultValue: value.replace(/_/g, " ") });

  useEffect(() => {
    let cancelled = false;
    apiClient.get<{ data: QWallBusinessUnit[] }>("/production/pack-and-ship/business-units/")
      .then(({ data }) => { if (!cancelled) setBuCatalog(data.data); })
      .catch(() => { if (!cancelled) setBuError(tr("businessUnitsError")); });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      setLoading(true); setError("");
      try {
        if (!applied.start || !applied.end || applied.start > applied.end ||
          (Date.parse(applied.end) - Date.parse(applied.start)) / 86400000 > 366) {
          throw new Error(tr("invalidRange"));
        }
        const params = {
          start_date: applied.start, end_date: applied.end,
          ...(applied.bu.length ? { bu_id: applied.bu } : {}),
        };
        const [summary, opened, closed, scans, events, series, pending] = await Promise.all([
          get<Kpis>("kpis", params, controller.signal),
          get<Pallet>("pallets", { ...params, limit: rowsLimit }, controller.signal),
          get<Pallet>("closed-pallets", { ...params, limit: rowsLimit }, controller.signal),
          get<Piece>("pieces", { ...params, limit: rowsLimit }, controller.signal),
          get<Incident>("incidents", { ...params, limit: rowsLimit }, controller.signal),
          get<Trend>("trends", params, controller.signal),
          get<Incident>("blocked", { limit: rowsLimit, ...(applied.bu.length ? { bu_id: applied.bu } : {}) }, controller.signal),
        ]);
        if (controller.signal.aborted) return;
        setKpis(summary[0] || null);
        setPallets(opened); setClosedPallets(closed); setPieces(scans);
        setIncidents(events); setTrends(series); setBlocked(pending);
        setTruncated([opened, closed, scans, events, pending].some(rows => rows.length >= rowsLimit));
      } catch (e: unknown) {
        if (!controller.signal.aborted) setError(e instanceof Error ? e.message : tr("loadError"));
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    void load();
    return () => controller.abort();
  }, [applied, revision]); // translation reload handled by i18next render

  useEffect(() => {
    if (!dialog || dialog.kind !== "pallet") return;
    const controller = new AbortController();
    setPalletPieces([]); setDetailError(""); setDetailLoading(true);
    apiClient.get<{ data: Piece[] }>(
      `/production/pack-and-ship/pallets/${dialog.pallet.container_id}/pieces/`,
      { params: { limit: rowsLimit }, signal: controller.signal },
    ).then(({ data }) => { if (!controller.signal.aborted) setPalletPieces(data.data); })
      .catch((e: unknown) => { if (!controller.signal.aborted) setDetailError(e instanceof Error ? e.message : tr("loadError")); })
      .finally(() => { if (!controller.signal.aborted) setDetailLoading(false); });
    return () => controller.abort();
  }, [dialog]);

  useEffect(() => {
    if (!dialog) return;
    const onKey = (event: KeyboardEvent) => { if (event.key === "Escape") setDialog(null); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [dialog]);

  const data = useMemo(() => aggregate(trends, group), [trends, group]);
  const availablePartNumbers = useMemo(() =>
    Array.from(new Set([...pallets, ...closedPallets, ...pieces].map(row => row.part_number)
      .filter((part): part is string => !!part)))
      .sort((a, b) => a.localeCompare(b, undefined, { numeric: true })),
  [pallets, closedPallets, pieces]);
  const availableOperators = useMemo(() =>
    Array.from(new Set((reportTab === "pallets" ? pallets.map(row => row.created_by)
      : pieces.map(row => row.scanned_by))
      .filter((name): name is string => !!name)))
      .sort((a, b) => a.localeCompare(b)),
  [pallets, pieces, reportTab]);
  const filtered = useMemo(() => pallets.filter(row =>
    (status === "ALL" || row.status === status) &&
    (partNumber === "ALL" || row.part_number === partNumber) &&
    (operator === "ALL" || row.created_by === operator) &&
    [row.container_code, row.created_by || "", row.part_number || ""]
      .some(text => text.toLowerCase().includes(search.toLowerCase())),
  ), [pallets, status, partNumber, operator, search]);
  const shownPieces = useMemo(() => pieces.filter(row =>
    (partNumber === "ALL" || row.part_number === partNumber) &&
    (operator === "ALL" || row.scanned_by === operator) &&
    [row.serial_ssi || "", row.serial_client || "", row.container_code, row.part_number || ""]
      .some(value => value.toLowerCase().includes(search.toLowerCase()))
  ), [pieces, search, partNumber, operator]);
  const runSerialLookup = async () => {
    const serial = search.trim();
    if (!serial || serial.length > 128) {
      setLookupError(tr("invalidSerial"));
      setSerialLookup(null);
      return;
    }
    setLookupLoading(true);
    setLookupError("");
    try {
      const result = await apiClient.get<{ data: Piece[] }>("/production/pack-and-ship/pieces/find/", {
        params: { serial, ...(applied.bu.length ? { bu_id: applied.bu } : {}) },
      });
      setSerialLookup(result.data.data);
    } catch (e: unknown) {
      setSerialLookup(null);
      setLookupError(e instanceof Error ? e.message : tr("loadError"));
    } finally {
      setLookupLoading(false);
    }
  };
  const exportExcel = async (scope: string, extra: Record<string, unknown> = {}, filename?: string) => {
    setExporting(true); setExportError("");
    try {
      const result = await apiClient.get<Blob>("/production/pack-and-ship/export/", {
        params: { scope, start_date: applied.start, end_date: applied.end,
          ...(applied.bu.length ? { bu_id: applied.bu } : {}), ...extra },
        responseType: "blob",
      });
      const url = URL.createObjectURL(result.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename || `pack-and-ship-${scope}-${applied.start}-${applied.end}.xlsx`;
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e: unknown) {
      const response = (e as { response?: { status?: number } })?.response;
      setExportError(tr(response?.status === 413 ? "exportTooLarge" : "exportError"));
    } finally {
      setExporting(false);
    }
  };
  const exportSearch = () => {
    if (reportTab === "pieces" && serialLookup !== null) {
      void exportExcel("serial", { serial: search.trim() });
    } else {
      void exportExcel(reportTab, {
        search, part_number: partNumber === "ALL" ? "" : partNumber,
        operator: operator === "ALL" ? "" : operator,
        status: reportTab === "pallets" && status !== "ALL" ? status : "",
      });
    }
  };
  const exportDialog = () => {
    if (!dialog) return;
    if (dialog.kind === "pallet") {
      void exportExcel("pallet", { container_id: dialog.pallet.container_id },
        `pack-and-ship-${dialog.pallet.container_code.replace(/[^a-zA-Z0-9_-]/g, "_")}.xlsx`);
      return;
    }
    const scopes: Record<KpiKey, string> = {
      pallets_created: "pallets", pallets_closed: "closed-pallets", pieces_packed: "pieces",
      incidents: "incidents", blocked_rejections_current: "blocked",
    };
    void exportExcel(scopes[dialog.key]);
  };
  const kpiDefinitions: { key: KpiKey; accent: string }[] = [
    { key: "pallets_created", accent: "#2563eb" }, { key: "pallets_closed", accent: "#10b981" },
    { key: "pieces_packed", accent: "#3b82f6" }, { key: "incidents", accent: "#f59e0b" },
    { key: "blocked_rejections_current", accent: "#ef4444" },
  ];
  const onApply = () => {
    setDialog(null); setSerialLookup(null); setLookupError("");
    setPartNumber("ALL"); setOperator("ALL");
    apply(); setRevision(v => v + 1);
  };

  const header = (columns: string[]) => <thead><tr>{columns.map(col => <th key={col}>{tr(`columns.${col}`)}</th>)}</tr></thead>;
  const palletTable = (items: Pallet[]) => <div className="pas-table-scroll"><table className="pas-table">
    {header(["container", "bu", "part", "status", "pieces", "progress", "fillTime", "created", "closed", "operator"])}
    <tbody>{items.map(p => <tr key={p.container_id} onClick={() => setDialog({ kind: "pallet", pallet: p })}
      className="pas-clickable" tabIndex={0} role="button" onKeyDown={event => { if (event.key === "Enter") setDialog({ kind: "pallet", pallet: p }); }}>
      <td><strong>{p.container_code}</strong></td>
      <td>{p.business_unit || "—"}</td>
      <td>{p.part_number || "—"}</td>
      <td><span className={`pas-status ${p.status.toLowerCase()}`}>{statusLabel(p.status)}</span></td>
      <td>{p.packed_pieces}/{p.required_pieces}</td>
      <td><span className="pas-progress"><span style={{ width: `${percent(p.packed_pieces, p.required_pieces)}%` }} /></span> {percent(p.packed_pieces, p.required_pieces)}%</td>
      <td>{duration(durationSeconds(p))}</td><td>{time(p.created_at, locale)}</td><td>{time(p.closed_at, locale)}</td><td>{p.created_by || "—"}</td>
    </tr>)}{items.length === 0 && <tr><td colSpan={10} className="pas-empty">{tr("noData")}</td></tr>}</tbody>
  </table></div>;
  const pieceTable = (items: Piece[]) => <div className="pas-table-scroll"><table className="pas-table">
    {header(["container", "bu", "part", "ssiSerial", "clientSerial", "level", "operator", "scanned"])}
    <tbody>{items.map(p => <tr key={p.container_piece_id}>
      <td>{p.container_code}</td><td>{p.business_unit || "—"}</td><td>{p.part_number || "—"}</td><td>{p.serial_ssi || "—"}</td>
      <td>{p.serial_client || "—"}</td><td>{p.level_number}</td><td>{p.scanned_by || "—"}</td><td>{time(p.scanned_at, locale)}</td>
    </tr>)}{!items.length && <tr><td colSpan={8} className="pas-empty">{tr("noData")}</td></tr>}</tbody>
  </table></div>;
  const incidentTable = (items: Incident[]) => <div className="pas-table-scroll"><table className="pas-table">
    {header(["event", "container", "bu", "type", "reason", "approval", "detected", "ssiSerial", "clientSerial"])}
    <tbody>{items.map(i => <tr key={i.event_id ?? `blocked-${i.rejection_id}`}>
      <td>#{i.event_id ?? i.rejection_id}</td><td>{i.container_code}</td><td>{i.business_unit || "—"}</td><td>{incidentType(i.rejection_type)}</td>
      <td className="pas-wrap">{i.rejection_reason}</td><td>{i.approval_status}</td>
      <td>{time(i.detected_at, locale)}</td><td>{i.ssi_scan}</td><td>{i.client_scan || "—"}</td>
    </tr>)}{!items.length && <tr><td colSpan={9} className="pas-empty">{tr("noData")}</td></tr>}</tbody>
  </table></div>;

  const modalContent = () => {
    if (!dialog) return null;
    if (dialog.kind === "pallet") {
      const p = dialog.pallet;
      return <>
        <div className="pas-detail-summary"><strong>{p.container_code}</strong>
          <span className={`pas-status ${p.status.toLowerCase()}`}>{statusLabel(p.status)}</span>
          <span>{tr("columns.bu")}: {p.business_unit || "—"}</span>
          <span>{tr("columns.part")}: {p.part_number || "—"}</span>
          <span>{p.packed_pieces}/{p.required_pieces} {tr("columns.pieces")}</span>
          <span><Clock3 size={15} /> {duration(durationSeconds(p))}</span>
          <span>{time(p.created_at, locale)} → {time(p.closed_at, locale)}</span>
        </div>
        {detailLoading && <div className="pas-info">{tr("loading")}</div>}
        {detailError && <div className="pas-error">{detailError}</div>}
        {!detailLoading && !detailError && pieceTable(palletPieces)}
        {palletPieces.length >= rowsLimit && <p className="pas-muted">{tr("truncated")}</p>}
      </>;
    }
    const key = dialog.key;
    if (key === "pallets_created") return palletTable(pallets);
    if (key === "pallets_closed") return palletTable(closedPallets);
    if (key === "pieces_packed") return pieceTable(pieces);
    if (key === "incidents") return incidentTable(incidents);
    return incidentTable(blocked);
  };
  return <div className="pas-page pas-standard">
    <header className="pas-header"><div><h1>{tr("title")}</h1><p className="pas-muted">{tr("subtitle")}</p></div>
      <FilterBar draft={draft} setDraft={setDraft} onApply={onApply} loading={loading}
        showBU={false} showWorkcenter={false} showShift={false} defaultDatePreset="last_7_days"
        extra={<BUSelect value={draft.bu} onChange={(bu) => setDraft({ ...draft, bu })}
          options={buCatalog.map(bu => ({ value: String(bu.bu_id), label: bu.bu_name }))} />}
        after={<button type="button" className="pas-button" disabled={exporting || loading || !!error}
          onClick={() => void exportExcel("all")}><Download size={15}/> {tr("exportAll")}</button>} />
    </header>
    {exportError && <div className="pas-error" role="alert">{exportError}</div>}
    {buError && <div className="pas-error" role="alert">{buError}</div>}
    {error && <div className="pas-error" role="alert">{error}</div>}
    {loading && <div className="pas-info" role="status">{tr("loading")}</div>}
    {truncated && <div className="pas-info">{tr("truncated")}</div>}
    <section className="pas-kpis">
      {kpiDefinitions.map(({ key, accent }) => <button key={key} className="pas-kpi" onClick={() => setDialog({kind: "kpi", key})}>
        <span className="pas-kpi-label">{tr(`kpis.${key}`)}</span>
        <strong style={{ color: accent }}>{kpis?.[key]?.toLocaleString(locale) ?? "—"}</strong>
        <span className="pas-kpi-hint">{tr("viewDetail")}</span>
      </button>)}
    </section>
    <div className="pas-top-grid">
      <section className="pas-panel">
        <div className="pas-panel-head"><div><h2>{tr("fillTrend")}</h2><p className="pas-muted">{tr("fillTrendNote")}</p></div>
          <div className="pas-tabs">{(["day", "week", "month"] as Group[]).map(g =>
            <button key={g} className={group === g ? "active" : ""} onClick={() => setGroup(g)}>{tr(`group.${g}`)}</button>
          )}</div></div>
        <div className="pas-chart">{data.length ? <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{top: 12,right: 16,left: -12,bottom: 5}}>
            <CartesianGrid vertical={false} stroke="var(--color-border)" strokeDasharray="3 3"/>
            <XAxis dataKey="date" tick={{fontSize:11}} /><YAxis tick={{fontSize:11}} unit="h"/>
            <Tooltip formatter={(value) => [`${Number(value).toFixed(2)} h`, tr("hoursAvg")]} />
            <Line type="monotone" dataKey="hours" name={tr("hoursAvg")} stroke="#2563eb" strokeWidth={2} dot={{r:3}} connectNulls={false}/>
          </LineChart></ResponsiveContainer> : <p className="pas-empty">{tr("noClosedData")}</p>}</div>
      </section>
      <section className="pas-panel">
        <div className="pas-panel-head"><div><h2>{tr("dailyPalletTrend")}</h2><p className="pas-muted">{tr("closedByDate")}</p></div>
          <PackageCheck size={20} color="var(--color-text-secondary)"/></div>
        <div className="pas-chart">{data.length ? <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{top:12,right:16,left:-12,bottom:5}}>
            <CartesianGrid vertical={false} stroke="var(--color-border)" strokeDasharray="3 3"/>
            <XAxis dataKey="date" tick={{fontSize:11}}/><YAxis tick={{fontSize:11}} allowDecimals={false}/>
            <Tooltip formatter={(value) => [Number(value), tr("kpis.pallets_closed")]} />
            <Bar dataKey="count" name={tr("kpis.pallets_closed")} fill="#10b981" radius={[4,4,0,0]}/>
          </BarChart></ResponsiveContainer> : <p className="pas-empty">{tr("noClosedData")}</p>}</div>
      </section>
    </div>
    <section className="pas-panel">
      <div className="pas-panel-head"><div><h2>{tr("reportTitle")}</h2>
        <p className="pas-muted">{reportTab === "pallets" ? tr("reportNote") : tr("pieceReportNote")}</p></div>
        <div className="pas-tabs pas-report-tabs" role="tablist" aria-label={tr("reportTitle")}>
          <button type="button" role="tab" aria-selected={reportTab === "pallets"}
            className={reportTab === "pallets" ? "active" : ""}
            onClick={() => { setReportTab("pallets"); setSearch(""); setPartNumber("ALL"); setOperator("ALL"); setSerialLookup(null); setLookupError(""); }}>
            {tr("tabs.pallets")}</button>
          <button type="button" role="tab" aria-selected={reportTab === "pieces"}
            className={reportTab === "pieces" ? "active" : ""}
            onClick={() => { setReportTab("pieces"); setSearch(""); setPartNumber("ALL"); setOperator("ALL"); setSerialLookup(null); setLookupError(""); }}>
            {tr("tabs.pieces")}</button>
        </div></div>
      <div className="pas-toolbar pas-report-toolbar">
        <label className="pas-search"><Search size={16}/><input
          aria-label={reportTab === "pieces" ? tr("searchSerial") : tr("search")}
          value={search} onChange={e => { setSearch(e.target.value); setSerialLookup(null); setLookupError(""); }}
          onKeyDown={e => { if (e.key === "Enter" && reportTab === "pieces") void runSerialLookup(); }}
          placeholder={reportTab === "pieces" ? tr("searchSerial") : tr("search")}/></label>
        <select aria-label={tr("filterPartNumber")} value={partNumber} onChange={e => setPartNumber(e.target.value)}>
          <option value="ALL">{tr("allPartNumbers")}</option>
          {availablePartNumbers.map(part => <option key={part} value={part}>{part}</option>)}
        </select>
        <select aria-label={tr("filterOperator")} value={operator} onChange={e => setOperator(e.target.value)}>
          <option value="ALL">{tr("allOperators")}</option>
          {availableOperators.map(name => <option key={name} value={name}>{name}</option>)}
        </select>
        {reportTab === "pallets" ? (
          <select aria-label={tr("filterStatus")} value={status} onChange={e => setStatus(e.target.value)}>
            <option value="ALL">{tr("allStatuses")}</option>
            {["OPEN","CLOSED","PARTIAL","CANCELLED","TRANSFERRED"].map(v =>
              <option key={v} value={v}>{statusLabel(v)}</option>)}
          </select>
        ) : (
          <button type="button" className="pas-button primary" disabled={lookupLoading || !search.trim()}
            onClick={() => void runSerialLookup()}>{lookupLoading ? tr("loading") : tr("findAnyDate")}</button>
        )}
        <button type="button" className="pas-button" disabled={exporting || loading || lookupLoading || !!error}
          onClick={exportSearch}><Download size={15}/> {tr("exportSearch")}</button>
      </div>
      {lookupError && reportTab === "pieces" && <div role="alert" className="pas-error">{lookupError}</div>}
      {reportTab === "pallets" ? <>{palletTable(filtered)}
        <p className="pas-muted pas-count">{filtered.length} {tr("records")}</p></> :
        <>{serialLookup !== null && <p className="pas-info">{tr("globalSearchNotice")}</p>}
          {pieceTable(serialLookup ?? shownPieces)}
          <p className="pas-muted pas-count">{(serialLookup ?? shownPieces).length} {tr("records")}</p>
        </>}
    </section>
    {dialog && <div className="pas-overlay" onMouseDown={e => { if (e.target === e.currentTarget) setDialog(null); }}>
      <section role="dialog" aria-modal="true" aria-label={dialog.kind === "pallet" ? dialog.pallet.container_code : tr(`kpis.${dialog.key}`)} className="pas-modal">
        <div className="pas-modal-header"><h2>{dialog.kind === "pallet" ? `${tr("palletDetail")}: ${dialog.pallet.container_code}` : tr(`kpis.${dialog.key}`)}</h2>
          <div className="pas-tabs">
            <button type="button" className="pas-button" disabled={exporting || loading || !!error || (dialog.kind === "pallet" && detailLoading)}
              onClick={exportDialog}><Download size={15}/> {tr("exportExcel")}</button>
            <button type="button" className="pas-icon-button" aria-label={tr("close")} onClick={() => setDialog(null)}><X size={19}/></button>
          </div></div>
        {exportError && <div className="pas-error" role="alert">{exportError}</div>}
        {modalContent()}
      </section></div>}
  </div>;
}
