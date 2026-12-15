import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { TxItem } from "../api/types";
import DecisionBadge from "../components/DecisionBadge";
import { ErrorBox, PageTitle } from "../components/MetricCards";
import { EmptyState, Skeleton } from "../components/ui";
import { dt, dzd, num, STATUS_FR, VERDICT_FR } from "../lib/format";
import { RequireRole } from "./guard";

const PAGE = 50;

function TxInner() {
  const [f, setF] = useState({ decision: "", status: "", source: "live", payer_id: "", merchant_id: "" });
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<{ total: number; items: TxItem[] } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    const qs = new URLSearchParams({ limit: String(PAGE), offset: String(offset) });
    Object.entries(f).forEach(([k, v]) => v && qs.set(k, v));
    api<{ total: number; items: TxItem[] }>(`/api/analyst/transactions?${qs}`).then(setData).catch((e) => setErr(e.message));
  }, [f, offset]);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => { setOffset(0); setF({ ...f, [k]: e.target.value }); };
  return (
    <div>
      <PageTitle title="Transactions" sub="« En direct » = paiements faits dans la démo ; « historique » = dataset synthétique chargé (non scoré)." />
      <div className="card mb-4 grid gap-3 sm:grid-cols-5">
        <div><label className="label">Source</label><select className="input" value={f.source} onChange={set("source")} data-testid="f-source">
          <option value="live">En direct</option><option value="seed_csv">Historique synthétique</option><option value="all">Tout</option></select></div>
        <div><label className="label">Décision</label><select className="input" value={f.decision} onChange={set("decision")} data-testid="f-decision">
          <option value="">Toutes</option><option value="AUTHORIZE">Autorisé</option><option value="REVIEW">Examen</option><option value="BLOCK">Bloqué</option></select></div>
        <div><label className="label">Statut</label><select className="input" value={f.status} onChange={set("status")}>
          <option value="">Tous</option>{["SETTLED", "HELD_REVIEW", "BLOCKED", "REJECTED_FUNDS"].map((s) => <option key={s} value={s}>{STATUS_FR[s]}</option>)}</select></div>
        <div><label className="label">Client</label><input className="input" placeholder="P00404" value={f.payer_id} onChange={set("payer_id")} /></div>
        <div><label className="label">Commerçant</label><input className="input" placeholder="M00248" value={f.merchant_id} onChange={set("merchant_id")} /></div>
      </div>
      <ErrorBox error={err} />
      <div className="card overflow-x-auto p-0">
        <table className="w-full" data-testid="tx-table"><thead><tr><th className="th">Paiement</th><th className="th">Date</th><th className="th">Client</th><th className="th">Commerçant</th><th className="th">Montant</th><th className="th">Décision</th><th className="th">Statut</th><th className="th" title="max(probabilité du modèle, plancher du garde-fou) : voir le reçu de décision">Score affiché</th><th className="th">Verdict</th></tr></thead>
          <tbody>{data?.items.map((t) => (
            <tr key={t.id} className="hover:bg-surface-2">
              <td className="td"><Link to={`/analyste/paiements/${t.id}`} className="text-brand-700 underline">{t.id}</Link></td>
              <td className="td text-xs">{dt(t.created_at)}</td><td className="td">{t.payer_user_id}</td><td className="td text-xs">{t.merchant_name}</td>
              <td className="td tabular-nums">{dzd(t.amount_centimes)}</td><td className="td"><DecisionBadge decision={t.decision} /></td>
              <td className="td text-xs">{STATUS_FR[t.status]}</td><td className="td tabular-nums">{t.score?.toFixed(2) ?? "—"}</td>
              <td className="td text-xs">{t.verdict ? VERDICT_FR[t.verdict] : t.alert_id ? "en attente" : ""}</td></tr>))}</tbody></table>
        {data === null && !err && <div className="p-4"><Skeleton lines={5} /></div>}
        {data?.items.length === 0 && <div className="p-4"><EmptyState title="Aucune transaction pour ces filtres">Les paiements live apparaissent ici ; choisissez « historique » pour l'historique synthétique.</EmptyState></div>}
      </div>
      {data && <div className="mt-3 flex items-center gap-3 text-sm">
        <span>{num(data.total)} résultats · {offset + 1}–{Math.min(offset + PAGE, data.total)}</span>
        <button className="btn-ghost py-1" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Précédent</button>
        <button className="btn-ghost py-1" disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>Suivant</button></div>}
    </div>
  );
}
export default function Transactions() { return <RequireRole role="analyst"><TxInner /></RequireRole>; }
