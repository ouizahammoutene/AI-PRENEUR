import type { Candidate } from "../api/types";
import { RULE_FR } from "../lib/format";

/** Réglage d'un candidat : deux seuils et choix des garde-fous (règles qui imposent leur décision). */
export default function ThresholdPanel({ value, onChange, rules, disabled }: {
  value: Candidate; onChange: (c: Candidate) => void; rules: string[]; disabled?: boolean;
}) {
  const set = (k: "review_threshold" | "block_threshold") => (e: React.ChangeEvent<HTMLInputElement>) =>
    onChange({ ...value, [k]: Number(e.target.value) });
  const invalid = !(value.review_threshold > 0 && value.review_threshold <= value.block_threshold && value.block_threshold <= 1);
  return (
    <div className="space-y-3 text-sm" data-testid="threshold-panel">
      {(["review_threshold", "block_threshold"] as const).map((k) => (
        <div key={k}>
          <label className="label">{k === "review_threshold" ? "Seuil REVIEW (examen)" : "Seuil BLOCK (blocage)"} : {value[k].toFixed(2)}</label>
          <div className="flex items-center gap-2">
            <input type="range" min={0.01} max={1} step={0.01} value={value[k]} onChange={set(k)} disabled={disabled} className="flex-1" />
            <input type="number" min={0.01} max={1} step={0.01} value={value[k]} onChange={set(k)} disabled={disabled}
              className="input w-20 py-1" data-testid={`cand-${k}`} />
          </div>
        </div>))}
      {invalid && <p className="text-xs text-red-700">Il faut 0 &lt; REVIEW ≤ BLOCK ≤ 1.</p>}
      <div>
        <div className="label">Garde-fous (imposent leur décision)</div>
        {rules.map((r) => (
          <label key={r} className="flex items-center gap-2">
            <input type="checkbox" disabled={disabled} checked={value.floor_rules.includes(r)} data-testid={`rule-${r}`}
              onChange={(e) => onChange({ ...value, floor_rules: e.target.checked ? [...value.floor_rules, r] : value.floor_rules.filter((x) => x !== r) })} />
            {RULE_FR[r] ?? r}
          </label>))}
      </div>
    </div>
  );
}
