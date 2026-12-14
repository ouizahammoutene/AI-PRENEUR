import type { Reason } from "../api/types";

function kind(code: string): [string, string] {
  if (code.startsWith("RULE_")) return ["Règle", "bg-red-50 text-red-700 ring-red-200"];
  if (code.startsWith("SIGNAL_")) return ["Signal", "bg-slate-100 text-slate-600 ring-slate-200"];
  if (code.startsWith("MODEL_")) return ["Modèle", "bg-brand-50 text-brand-700 ring-brand-100"];
  return ["Info", "bg-slate-100 text-slate-600 ring-slate-200"];
}

/** Raisons en français clair : règles (décision plancher), signaux non bloquants, contributions du modèle. */
export default function ExplanationPanel({ reasons, compact = false }: { reasons: Reason[]; compact?: boolean }) {
  if (!reasons.length) return <p className="text-sm text-slate-500">Aucun signal de fraude notable.</p>;
  return (
    <ul className={compact ? "space-y-1" : "space-y-2"} data-testid="reasons">
      {reasons.map((r, i) => {
        const [k, cls] = kind(r.code);
        return (
          <li key={i} className="flex items-start gap-2 text-sm">
            <span className={`mt-0.5 shrink-0 rounded px-1.5 py-0.5 text-[10px] font-bold tracking-wide uppercase ring-1 ${cls}`}>{k}</span>
            <span className="text-slate-800">{r.label.replace(/^Signal \(non bloquant\) : /, "")}</span>
          </li>
        );
      })}
    </ul>
  );
}
