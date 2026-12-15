import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { QueueItem } from "../api/types";
import DecisionBadge from "../components/DecisionBadge";
import { ErrorBox, PageTitle } from "../components/MetricCards";
import { EmptyState, Skeleton } from "../components/ui";
import { usePolling } from "../hooks/usePolling";
import { dt, dzd } from "../lib/format";
import { RequireRole } from "./guard";

function AlertsInner() {
  const [q, setQ] = useState<QueueItem[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const load = () => api<QueueItem[]>("/api/analyst/queue").then(setQ).catch((e) => setErr(e.message));
  useEffect(() => { void load(); }, []);
  usePolling(load, 4000, true);
  return (
    <div>
      <PageTitle title="File de revue" sub="Alertes ouvertes : REVIEW d'abord, puis par score. Une alerte n'est pas une fraude confirmée tant qu'un analyste ne l'a pas qualifiée." />
      <ErrorBox error={err} />
      <div className="card overflow-x-auto p-0">
        <table className="w-full" data-testid="queue"><thead><tr><th className="th">Alerte</th><th className="th">Date</th><th className="th">Décision</th><th className="th" title="max(probabilité du modèle, plancher du garde-fou) : voir le reçu de décision">Score affiché</th><th className="th">Client</th><th className="th">Commerçant</th><th className="th">Montant</th><th className="th">Raison principale</th></tr></thead>
          <tbody>{q?.map((a) => (
            <tr key={a.alert_id} className="hover:bg-slate-50">
              <td className="td"><Link className="font-semibold text-brand-700 underline" to={`/analyste/paiements/${a.payment_id}`} data-testid={`open-${a.payment_id}`}>#{a.alert_id}</Link></td>
              <td className="td text-xs">{dt(a.created_at)}</td><td className="td"><DecisionBadge decision={a.decision} /></td>
              <td className="td tabular-nums">{a.score.toFixed(2)}</td><td className="td">{a.payer_user_id}</td><td className="td text-xs">{a.merchant_name}</td>
              <td className="td tabular-nums">{dzd(a.amount_centimes)}</td><td className="td max-w-md text-xs text-slate-700">{a.reasons[0]?.label.replace(/^Signal \(non bloquant\) : /, "")}</td>
            </tr>))}</tbody></table>
        {q === null && !err && <div className="p-4"><Skeleton lines={4} /></div>}
        {q && q.length === 0 && <div className="p-4"><EmptyState title="Aucune alerte ouverte">Les paiements mis en examen ou bloqués apparaissent ici.</EmptyState></div>}
      </div>
    </div>
  );
}
export default function Alerts() { return <RequireRole role="analyst"><AlertsInner /></RequireRole>; }
