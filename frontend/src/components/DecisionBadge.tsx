import type { Decision } from "../api/types";
import { STATUS_FR } from "../lib/format";

const D: Record<Decision, [string, string]> = {
  AUTHORIZE: ["Autorisé", "bg-emerald-100 text-emerald-800 ring-emerald-200"],
  REVIEW: ["Examen", "bg-amber-100 text-amber-900 ring-amber-200"],
  BLOCK: ["Bloqué", "bg-red-100 text-red-800 ring-red-200"],
};

export default function DecisionBadge({ decision }: { decision: Decision | null | undefined }) {
  if (!decision) return <span className="text-xs text-slate-400">historique</span>;
  const [label, cls] = D[decision];
  return <span data-decision={decision} className={`inline-flex rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ${cls}`}>{label}</span>;
}

export function StatusText({ status }: { status: string }) {
  return <span className="text-xs text-slate-600">{STATUS_FR[status] ?? status}</span>;
}

const SAME: Record<string, string> = { AUTHORIZE: "SETTLED", REVIEW: "HELD_REVIEW", BLOCK: "BLOCKED" };

/** Statut affiché seulement s'il apporte une information en plus de la décision (ex. solde insuffisant). */
export function ExtraStatus({ decision, status }: { decision: Decision | null | undefined; status: string }) {
  if (decision && SAME[decision] === status) return null;
  return <span className="ml-1 text-xs text-slate-500">{STATUS_FR[status] ?? status}</span>;
}
