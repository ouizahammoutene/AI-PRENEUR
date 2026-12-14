import { useState } from "react";
import type { GateOut } from "../api/types";

/** Contrôle automatique + validation humaine explicite avant toute promotion. */
export default function GateResult({ gate, promoted, onPromote }: {
  gate: GateOut; promoted: string | null; onPromote: (approvedBy: string) => Promise<void>;
}) {
  const [name, setName] = useState("");
  const [ok, setOk] = useState(false);
  const [busy, setBusy] = useState(false);
  return (
    <div className={`card border-2 ${gate.passed ? "border-emerald-300" : "border-red-300"}`} data-testid="gate">
      <h3 className="font-semibold">Contrôle avant promotion : {gate.passed ? "réussi" : "échec"}</h3>
      <ul className="mt-2 space-y-1 text-sm">{gate.checks.map((c, i) => (
        <li key={i} className="flex gap-2"><span className={c.ok ? "text-emerald-700" : "text-red-700"}>{c.ok ? "✔" : "✘"}</span>
          <span>{c.critere} — <span className="text-slate-500">{c.valeur}</span></span></li>))}</ul>
      <p className="mt-2 text-xs text-slate-500">{gate.note}</p>
      {promoted && <p className="mt-3 rounded bg-emerald-50 px-3 py-2 text-sm text-emerald-800" data-testid="promoted">Promu en production : {promoted}</p>}
      {gate.passed && !promoted && (
        <div className="mt-4 space-y-2 border-t border-slate-100 pt-3">
          <div className="text-sm font-semibold">Validation humaine</div>
          <input className="input" placeholder="Nom de la personne qui valide" value={name} onChange={(e) => setName(e.target.value)} data-testid="approver" />
          <label className="flex items-start gap-2 text-xs"><input type="checkbox" checked={ok} onChange={(e) => setOk(e.target.checked)} data-testid="confirm-promo" />
            Je confirme que ces seuils et garde-fous remplaceront ceux de la production pour les prochains paiements (données synthétiques, démo).</label>
          <button className="btn-primary bg-violet-700 hover:bg-violet-800" disabled={!ok || name.trim().length < 3 || busy} data-testid="promote"
            onClick={async () => { setBusy(true); try { await onPromote(name); } finally { setBusy(false); } }}>Promouvoir en production</button>
        </div>)}
    </div>
  );
}
