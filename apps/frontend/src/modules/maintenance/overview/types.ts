export interface MaintenanceBU_MTBF {
  bu: string;
  operating_hours: number;
  total_failures: number;
  mtbf_hours: number | null;
}

export interface MaintenanceBUMetrics extends MaintenanceBU_MTBF {
  downtime_hours: number;
  down_hours: number;
  setup_hours: number;
  idle_hours: number;
  planned_hours: number;
  failure_hours: number;
  down_events: number;
  mttr_hours: number | null;
}

export interface MaintenanceKPIs {
  metrics_by_bu?: MaintenanceBUMetrics[];
  mtbf_by_bu?: MaintenanceBU_MTBF[];
  mtbf_scope?: "plant" | "selected_bu";
  operating_hours:  number;
  downtime_hours:   number;
  down_hours:       number;
  setup_hours:      number;
  idle_hours:       number;
  total_failures:   number;
  down_events:      number;
  mtbf_operating_hours: number;
  mttr_hours:       number | null;
  mtbf_hours:       number | null;
  availability_pct: number | null;
}

export interface DowntimeReason {
  reason:       string;
  total_events: number;
  total_hours:  number;
  percentage:   number;
}

export interface DowntimeDetail {
  Log_Date:              string;
  Log_Hours:             number;
  Status:                string;
  Reason:                string;
  Notes:                 string;
  Workcenter:            string;
  Shift:                 string | null;
  Part_No:               string | null;
  Operation_No:          string | null;
  Operation_Description: string | null;
  Job_No:                string | null;
}

export interface DateRange {
  start: string;  // YYYY-MM-DD
  end:   string;
}


export interface OEEBUData {
  bu: string;
  operating_hours: number;
  plan_hours: number;
  ideal_hours_total: number;
  good_qty: number;
  scrap_qty: number;
  total_qty: number;
  availability_pct: number;
  performance_pct: number;
  quality_pct: number;
  oee_pct: number;
}

export interface OEEData {
  source?: "manual" | "plex";
  by_bu?: OEEBUData[];
  date:             string;
  availability_pct: string;
  performance_pct:  string;
  quality_pct:      string;
  oee_pct:          string;
  recorded_at:      string;
}

export interface OEETrendPoint {
  date:            string;  // "2026-03"
  oee_pct:          number;
  availability_pct: number;
  performance_pct:  number;
  quality_pct:      number;
}

export interface DowntimeByMonth {
  date:        string;  // "2026-03"
  reason:       string;
  total_events: number;
  total_hours:  number;
}

export interface DashboardTarget {
  metric_key:   string;
  target_value: number;
  comparison:   "gte" | "lte";
  label_es:     string;
  label_en:     string;
  unit:         string;
}

export interface WRKpis {
  total_wr:       number;
  total_hours:    number;
  completed_pct:  number;
  pending_count:  number;
  avg_hours:      number;
  top_failure:    string;
  avg_lead_time:  number | null;  // ahora es MTTR en horas
  backlog:        number;         // Open WIs (todos los pending)
  overdue:        number;         // pending con due_date vencida
}