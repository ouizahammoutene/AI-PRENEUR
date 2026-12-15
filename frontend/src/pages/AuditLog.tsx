import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { AuditEntry } from "../api/types";
import { ErrorBox, PageTitle } from "../components/MetricCards";
import { EmptyState, Skeleton } from "../components/ui";
import { dt } from "../lib/format";
import { RequireRole } from "./guard";

const ACTIONS = ["", "PAYMENT_REQUEST_CREATED", "PAYMENT_REQUEST_VIEWED", "PAYMENT_DECIDED", "TRANSFER_SETTLED", "REPLAY_REJECTED",
  "EXPIRED_TOKEN_REJECTED", "ANALYST_VERDICT", "DEMO_LOGIN", "DATABASE_SEEDED"];

function AuditInner() {
  const [action, setAction] = useState("");
  const [rows, setRows] = useState<AuditEntry[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { setRows(null); api<AuditEntry[]>(`/api/analyst/audit?limit=300${action ? `&action=${action}` : ""}`).then(setRows).catch((e) => setErr(e.message)); }, [action]);
  return (
    <div>
      <PageTitle title="Journal d'audit et des décisions" sub="Ajout seulement : chaque création de demande, consultation, décision, transfert et verdict est tracé." />
      <select className="input mb-4 w-auto" value={action} onChange={(e) => setAction(e.target.value)}>{ACTIONS.map((a) => <option key={a} value={a}>{a || "Toutes les actions"}</option>)}</select>
      <ErrorBox error={err} />
      <div className="card overflow-x-auto p-0"><table className="w-full"><thead><tr><th className="th">Date</th><th className="th">Acteur</th><th className="th">Action</th><th className="th">Objet</th><th className="th">Détails</th></tr></thead>
        <tbody>{(rows ?? []).map((r) => (<tr key={r.id}><td className="td text-xs whitespace-nowrap">{dt(r.ts)}</td><td className="td text-xs">{r.actor}</td><td className="td text-xs font-semibold">{r.action}</td>
          <td className="td text-xs">{r.entity_type} {r.entity_id}</td><td className="td font-mono text-[11px] text-slate-600">{JSON.stringify(r.details)}</td></tr>))}</tbody></table>
        {rows === null && !err && <div className="p-4"><Skeleton lines={5} /></div>}
        {rows?.length === 0 && <div className="p-4"><EmptyState title="Aucun événement pour ce filtre" /></div>}</div>
    </div>
  );
}
export default function AuditLog() { return <RequireRole role="analyst"><AuditInner /></RequireRole>; }
