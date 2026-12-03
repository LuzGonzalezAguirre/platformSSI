import { useTranslation } from "react-i18next";
import { RefreshCw, Play } from "lucide-react";
import DateRangeSelector, { PresetGroup } from "./DateRangeSelector";
import type { DatePreset } from "./date-presets";
import BUSelect from "./BUSelect";
import WorkcenterSelect from "./WorkcenterSelect";
import ShiftSelect from "./ShiftSelect";
import { StandardFilters } from "./StandardFilters.types";
import { useFilterChoices } from "./useFilterChoices";

interface Props {
  draft: StandardFilters;
  setDraft: (f: StandardFilters) => void;
  onApply: () => void;
  loading?: boolean;
  extra?: React.ReactNode;
  before?: React.ReactNode;
  after?: React.ReactNode;
  dateAddon?: React.ReactNode;
  showBU?: boolean;
  showWorkcenter?: boolean;
  showShift?: boolean;
  filterScope?: "default" | "cogp" | "maintenance";
  dateExtraGroups?: PresetGroup[];
  defaultDatePreset?: DatePreset;
}

export default function FilterBar({
  draft, setDraft, onApply, loading, extra, before, after, dateAddon,
  showBU = true, showWorkcenter = true, showShift = true,
  filterScope = "default",
  dateExtraGroups, defaultDatePreset = "today",
}: Props) {
  const { i18n } = useTranslation();
  const lang = i18n.language.startsWith("es") ? "es" : "en";
  const { choices } = useFilterChoices(filterScope);

  const optionsForBU = (bu: string[]) => filterScope === "maintenance" && bu.length
    ? choices.workcenter.filter((wc) => wc.bu != null && bu.includes(wc.bu))
    : choices.workcenter;
  const changeBU = (bu: string[]) => {
    if (filterScope !== "maintenance") { setDraft({ ...draft, bu }); return; }
    const allowed = new Set(optionsForBU(bu).map((wc) => wc.value));
    setDraft({ ...draft, bu, workcenter: draft.workcenter.filter((wc) => allowed.has(wc)) });
  };

  return (
    <div style={s.bar}>
      {before}
      <DateRangeSelector
        value={{ start: draft.start, end: draft.end }}
        onChange={(range) => setDraft({ ...draft, ...range })}
        defaultPreset={defaultDatePreset}
        extraGroups={dateExtraGroups}
        triggerAddon={dateAddon}
      />
      {showBU && (
        <BUSelect value={draft.bu} onChange={changeBU} options={choices.bu} />
      )}
      {showWorkcenter && (
        <WorkcenterSelect
          value={draft.workcenter}
          onChange={(workcenter) => setDraft({ ...draft, workcenter })}
          options={optionsForBU(draft.bu)}
        />
      )}
      {showShift && (
        <ShiftSelect value={draft.shift} onChange={(shift) => setDraft({ ...draft, shift })} />
      )}
      {extra}
      <button
        type="button"
        onClick={onApply}
        disabled={loading}
        style={{ ...s.loadBtn, opacity: loading ? 0.7 : 1, cursor: loading ? "default" : "pointer" }}
      >
        {loading ? <RefreshCw size={16} style={{ animation: "spin 1s linear infinite" }} /> : <Play size={16} />}
        <span>{lang === "es" ? "Cargar" : "Load"}</span>
      </button>
      {after}
    </div>
  );
}

const s: Record<string, React.CSSProperties> = {
  bar: { display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" },
  loadBtn: {
    display: "flex", alignItems: "center", gap: "0.375rem", padding: "0.4375rem 1rem",
    background: "var(--color-primary, #3b82f6)", color: "#fff", border: "none",
    borderRadius: "var(--radius-md)", fontSize: "0.8125rem", fontWeight: 600,
  },
};
