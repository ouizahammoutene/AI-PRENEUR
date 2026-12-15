import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api/client";
import type { PaymentDetail, Verdict } from "../api/types";
import DecisionBadge from "../components/DecisionBadge";
import DecisionReceipt from "../components/DecisionReceipt";
import TraceTimeline from "../components/TraceTimeline";
import ExplanationPanel from "../components/ExplanationPanel";
import { ErrorBox, PageTitle } from "../components/MetricCards";
import { ErrorState, Skeleton } from "../components/ui";
import { dt, dzd, STATUS_FR, VERDICT_FR } from "../lib/format";
import { RequireRole } from "./guard";

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return <div className="flex justify-between gap-4 border-t border-slate-100 py-1.5 text-sm"><span className="text-slate-500">{k}</span><span className="text-right font-medium">{v}</span></div>;
}

function DetailInner() {
  const { id = "" } = useParams();
  const [d, setD] = useState<PaymentDetail | null>(null);
  const [comment, setComment] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const load = () => api<PaymentDetail>(`/api/analyst/payments/${id}`).then(setD).catch((e) => setErr(e.message));
  useEffect(() => { void load(); }, [id]);

  const verdict = async (v: Verdict) => {
    if (!d?.alert) return;
    setErr(null); setMsg(null);
    try {
      const r = await api<{ note: string }>(`/api/analyst/alerts/${d.alert.id}/verdict`, { method: "POST", body: { verdict: v, comment } });
      setMsg(`${VERDICT_FR[v]} — ${r.note}`); setComment(""); await load();
    } catch (e) { setErr((e as Error).message); }
  };
  if (!d) return err ? <ErrorState error={err} onRetry={() => { setErr(null); void load(); }} /> : <Skeleton lines={6} />;
  const last = d.verdicts[d.verdicts.length - 1];
  const canQualify = !!d.alert && (!last || last.verdict === "TRANSFERRED");
  const mismatch = d.beneficiary_account_id && d.beneficiary_account_id !== d.merchant_account_id;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link to="/analyste/file" className="text-sm text-brand-700 underline">← File d'alertes</Link>
        <Link to={`/analyste/graphe?type=payment&id=${d.id}`} className="btn-ghost py-1 text-xs" data-testid="open-graph">Voir les relations de ce paiement</Link>
      </div>
      <PageTitle title={`Paiement ${d.id}`} sub={<span className="flex items-center gap-2"><DecisionBadge decision={d.decision} /> {STATUS_FR[d.status]} · {d.model_version ?? "historique synthétique"}</span>} />
      <DecisionReceipt sb={d.score_breakdown} decision={d.decision} />
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="card lg:col-span-2">
          <h2 className="mb-3 font-semibold">Pourquoi cette décision ?</h2>
          <ExplanationPanel reasons={d.reasons} />
          {d.score_breakdown?.probabilite_modele != null && d.score_breakdown.seuil_review != null && d.score_breakdown.probabilite_modele < d.score_breakdown.seuil_review && d.decision !== "AUTHORIZE" && (
            <p className="note mt-3" data-testid="model-would-authorize">
              Le modèle seul aurait <strong>autorisé</strong> ce paiement (probabilité {d.score_breakdown.probabilite_modele.toFixed(4)} &lt; seuil {d.score_breakdown.seuil_review.toFixed(4)}).
              Les facteurs « Modèle » ci-dessus ont poussé le score sans atteindre le seuil : la décision vient du garde-fou.</p>)}
          <p className="mt-3 text-xs text-slate-500">« Règle » = garde-fou qui impose au moins cette décision ; « Signal » = indice affiché mais non bloquant ; « Modèle » = facteur qui a le plus poussé le score XGBoost.</p>
        </div>
        <div className="card" data-testid="verdict-box">
          <h2 className="mb-2 font-semibold">Verdict de l'analyste</h2>
          {d.verdicts.map((v, i) => (
            <div key={i} className="mb-2 rounded-lg bg-slate-50 px-3 py-2 text-sm" data-testid="verdict-entry">
              <strong>{VERDICT_FR[v.verdict]}</strong>{v.simulated ? <span className="ml-2 rounded bg-slate-200 px-1 text-[10px] uppercase">simulé</span> : null}
              <div className="text-xs text-slate-500">{v.analyst} · {dt(v.created_at)}{v.comment ? ` · ${v.comment}` : ""}</div>
            </div>))}
          {!d.alert && <p className="text-sm text-slate-500">Paiement autorisé : pas d'alerte à qualifier.</p>}
          {canQualify && (
            <div className="space-y-2">
              <textarea className="input h-20" placeholder="Commentaire (facultatif)" value={comment} onChange={(e) => setComment(e.target.value)} />
              <div className="grid gap-2">
                <button className="btn-primary bg-red-600 hover:bg-red-700" onClick={() => verdict("CONFIRMED_FRAUD")} data-testid="v-fraud">Fraude confirmée</button>
                <button className="btn-primary bg-emerald-600 hover:bg-emerald-700" onClick={() => verdict("LEGITIMATE")} data-testid="v-legit">Légitime (fausse alerte)</button>
                <button className="btn-ghost" onClick={() => verdict("TRANSFERRED")} data-testid="v-transfer">Transmettre à une autre équipe</button>
              </div>
              <p className="text-xs text-slate-500">Un verdict ne déplace aucun argent : un paiement retenu ou bloqué reste non exécuté.</p>
            </div>)}
          {msg && <p className="mt-2 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800" data-testid="verdict-msg">{msg}</p>}
          <div className="mt-2"><ErrorBox error={err} /></div>
        </div>
      </div>
      <TraceTimeline paymentId={d.id} />
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card">
          <h2 className="mb-2 font-semibold">Paiement</h2>
          <Row k="Date" v={dt(d.created_at)} /><Row k="Montant" v={dzd(d.amount_centimes)} />
          <Row k="Commerçant" v={`${d.merchant_name} (${d.merchant_id})`} /><Row k="Compte du commerçant" v={d.merchant_account_id} />
          <Row k="Bénéficiaire du QR" v={<span className={mismatch ? "text-red-700" : ""}>{d.beneficiary_account_id ?? "—"}{mismatch ? " ≠ compte du commerçant" : ""}</span>} />
          <Row k="QR" v={`${d.qr_type ?? "—"}${d.qr_age_s !== null ? ` · généré il y a ${Math.round(d.qr_age_s)} s` : ""}`} />
          <Row k="Appareil" v={`${d.device_id ?? "—"} ${d.device_os ?? ""}`} />
          <Row k="Position du client" v={d.payer_lat !== null ? `${d.payer_lat.toFixed(4)}, ${d.payer_lon?.toFixed(4)}` : "non partagée"} />
          <Row k="Mouvement d'argent" v={d.ledger.length ? `${d.ledger.length} écritures au grand livre` : "aucun"} />
        </div>
        <div className="card">
          <h2 className="mb-2 font-semibold">Client {d.payer_user_id}</h2>
          <Row k="Wilaya" v={d.payer_home_wilaya} /><Row k="Paiements antérieurs" v={d.payer_context.n} />
          <Row k="Appareils distincts" v={d.payer_context.n_devices} /><Row k="Cet appareil déjà vu" v={d.payer_context.device_seen_before ? `oui (${d.payer_context.device_seen_before} fois)` : "non"} />
          <h3 className="mt-4 mb-1 text-xs font-semibold text-slate-500 uppercase">Derniers paiements</h3>
          <table className="w-full"><tbody>{d.payer_recent.map((p) => (
            <tr key={p.id} className={p.id === d.id ? "bg-brand-50" : ""}><td className="td text-xs">{dt(p.created_at)}</td><td className="td text-xs">{p.merchant_id}</td>
              <td className="td text-xs tabular-nums">{dzd(p.amount_centimes)}</td><td className="td text-xs">{p.device_id}</td><td className="td"><DecisionBadge decision={p.decision} /></td></tr>))}</tbody></table>
        </div>
      </div>
    </div>
  );
}
export default function AlertDetail() { return <RequireRole role="analyst"><DetailInner /></RequireRole>; }
