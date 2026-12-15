import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { Timeline } from "../api/types";
import { dt } from "../lib/format";
import { Loaded } from "./ui";

/** Traçabilité : uniquement les événements réellement enregistrés ; sinon « non journalisé ». */
export default function TraceTimeline({ paymentId }: { paymentId: string }) {
  const [t, setT] = useState<Timeline | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const load = useCallback(() => api<Timeline>(`/api/analyst/payments/${paymentId}/timeline`).then((r) => { setT(r); setErr(null); }).catch((e) => setErr(e.message)), [paymentId]);
  useEffect(() => { void load(); }, [load]);
  return (
    <div className="card" data-testid="timeline">
      <h2 className="font-semibold">Traçabilité de la transaction</h2>
      <p className="mb-3 text-xs text-slate-500">Reconstruite uniquement depuis la base (demandes, paiements, grand livre, alertes, verdicts, journal d'audit). Chaque événement cite sa source.</p>
      <Loaded data={t} error={err} onRetry={load}>{(t) => (
        <ol className="relative space-y-5 border-l border-slate-200 pl-5">
          {t.steps.map((s, i) => (
            <li key={s.etape} data-testid={`timeline-${s.etape}`}>
              <span className="absolute -left-[9px] mt-0.5 grid h-4 w-4 place-items-center rounded-full border border-brand-200 bg-brand-50 font-mono text-[9px] text-brand-700">{i + 1}</span>
              <div className="text-sm font-semibold text-slate-900">{s.titre}</div>
              <ul className="mt-1 space-y-1.5">
                {s.evenements.map((e, k) => {
                  const key = `${s.etape}-${k}`;
                  const hasDetails = Object.keys(e.details ?? {}).length > 0;
                  return (
                    <li key={k} className={`text-sm ${e.enregistre ? "text-slate-800" : "text-slate-500 italic"}`}>
                      <span className="mr-2 font-mono text-xs text-slate-500">{e.ts ? dt(e.ts) : "—"}</span>{e.label}
                      <div className="font-mono text-[10px] text-slate-500">source : {e.source}
                        {hasDetails && <button className="ml-2 text-brand-700 underline" onClick={() => setOpen(open === key ? null : key)}>{open === key ? "masquer" : "détails"}</button>}</div>
                      {open === key && <pre className="mt-1 max-h-56 overflow-auto rounded bg-night p-2 text-[10px] text-slate-600">{JSON.stringify(e.details, null, 1)}</pre>}
                    </li>);
                })}
              </ul>
            </li>))}
        </ol>)}
      </Loaded>
    </div>
  );
}
