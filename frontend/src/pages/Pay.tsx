import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, uuid } from "../api/client";
import type { ConfirmOut, Me, PayView } from "../api/types";
import DecisionBadge from "../components/DecisionBadge";
import ExplanationPanel from "../components/ExplanationPanel";
import { ErrorBox } from "../components/MetricCards";
import { ErrorState, Skeleton } from "../components/ui";
import { dzd, STATUS_FR } from "../lib/format";
import { WILAYAS } from "../lib/wilayas";
import { RequireRole } from "./guard";

type DeviceChoice = "usual" | "new";
type PosChoice = "merchant" | "last" | "wilaya" | "none";

function PayInner() {
  const { token = "" } = useParams();
  const [view, setView] = useState<PayView | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [res, setRes] = useState<ConfirmOut | null>(null);
  const [busy, setBusy] = useState(false);
  const [device, setDevice] = useState<DeviceChoice>("usual");
  const [newDeviceId] = useState(() => "DSIM-" + uuid().slice(0, 8).toUpperCase());
  const [pos, setPos] = useState<PosChoice>("merchant");
  const [wilaya, setWilaya] = useState("Oran");
  // Clé d'idempotence fixée pour cette page : un double clic ou une nouvelle tentative renvoie la même réponse.
  const [idemKey] = useState(() => uuid());

  useEffect(() => {
    Promise.all([api<PayView>(`/api/pay/${token}`), api<Me>("/api/me")])
      .then(([v, m]) => { setView(v); setMe(m); }).catch((e) => setErr(e.message));
  }, [token]);

  const signals = useMemo(() => {
    const dev = device === "usual" && me?.usual_device
      ? { device_id: me.usual_device.device_id, device_os: me.usual_device.device_os }
      : { device_id: newDeviceId, device_os: "Android" };
    let loc: { lat?: number; lon?: number } = {};
    if (pos === "merchant" && view) loc = { lat: view.merchant_lat, lon: view.merchant_lon };
    if (pos === "last" && me?.last_location) loc = { lat: me.last_location.lat, lon: me.last_location.lon };
    if (pos === "wilaya") loc = { lat: WILAYAS[wilaya][0], lon: WILAYAS[wilaya][1] };
    return { ...dev, ...loc };
  }, [device, pos, wilaya, me, view, newDeviceId]);

  const confirm = async () => {
    setBusy(true); setErr(null);
    try {
      // Le corps ne contient QUE la clé d'idempotence et les signaux : montant et commerçant sont relus par le serveur.
      setRes(await api<ConfirmOut>(`/api/pay/${token}/confirm`, { method: "POST", body: { idempotency_key: idemKey, ...signals } }));
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };

  if (!view) return <div className="mx-auto max-w-lg">{err ? <ErrorState error={err} /> : <Skeleton lines={4} />}</div>;
  const payable = view.status === "PENDING" && !res;
  const tone = res ? { AUTHORIZE: "border-emerald-300", REVIEW: "border-amber-300", BLOCK: "border-red-300" }[res.decision] : "";
  const headline = res ? { AUTHORIZE: ["Paiement autorisé", "text-emerald-700"], REVIEW: ["Paiement en examen", "text-amber-700"], BLOCK: ["Paiement bloqué", "text-red-700"] }[res.decision] : null;

  return (
    <div className="mx-auto grid max-w-5xl gap-6 lg:grid-cols-[1fr_360px]">
      <div className="space-y-4">
        <div className="card" data-testid="pay-summary">
          <div className="text-xs font-semibold tracking-wide text-brand-700 uppercase">Résumé du paiement</div>
          <div className="label mt-3">Payer</div>
          <div className="text-lg font-semibold" data-testid="pay-merchant">{view.merchant_name}</div>
          <div className="text-xs text-slate-500">{view.merchant_category} · {view.merchant_wilaya} · {view.merchant_id}</div>
          <div className="mt-4 text-4xl font-bold tabular-nums" data-testid="pay-amount">{dzd(view.amount_centimes)}</div>
          <div className="mt-1 text-xs text-slate-500">Montant fixé par le commerçant et relu par le serveur. Vérifiez le commerçant et le montant avant de confirmer.</div>
          <div className="mt-4 text-sm">Votre solde : <strong>{dzd(me?.wallet?.balance_centimes)}</strong></div>
          {view.status !== "PENDING" && !res && (
            <div className="mt-4 rounded-lg bg-slate-100 px-3 py-2 text-sm" data-testid="pay-unavailable">
              Ce QR n'est plus utilisable : {STATUS_FR[view.status] ?? view.status}.
            </div>
          )}
          {payable && <button className="btn-primary mt-5 w-full py-3 text-base" onClick={confirm} disabled={busy} data-testid="confirm-pay">
            {busy ? "Vérification…" : `Confirmer le paiement de ${dzd(view.amount_centimes)}`}</button>}
          <div className="mt-3"><ErrorBox error={err} /></div>
        </div>
        {res && headline && (
          <div className="fixed inset-0 z-40 overflow-y-auto bg-night/95 px-4 py-8" role="dialog" aria-modal="true">
            <div className={`card mx-auto max-w-lg border-2 ${tone}`} data-testid="pay-result">
              <div className="flex items-center gap-3"><DecisionBadge decision={res.decision} /><span className="text-xs text-slate-500">{res.status_label}</span></div>
              <div className={`mt-3 text-3xl font-semibold ${headline[1]}`} data-testid="pay-headline">{headline[0]}</div>
              <div className="mt-2 font-mono text-2xl tabular-nums">{dzd(res.amount_centimes)}</div>
              <div className="text-sm text-slate-600">{view.merchant_name}</div>
              {res.decision !== "AUTHORIZE" && <p className="mt-3 text-sm text-slate-700">Aucun montant n'a été débité. Le paiement est signalé à un analyste : un signalement n'est pas une accusation de fraude.</p>}
              {res.status === "REJECTED_FUNDS" && <p className="mt-3 text-sm text-slate-700">Solde insuffisant : aucun montant n'a été débité.</p>}
              <div className="mt-4"><div className="label">Raisons principales</div><ExplanationPanel reasons={res.reasons.slice(0, 3)} /></div>
              <p className="note mt-4" data-testid="simulated-note"><strong>Paiement simulé, aucun argent réel déplacé</strong> — portefeuilles de démonstration, données synthétiques. Solde de démo après l'opération : {dzd(res.payer_balance_centimes)}.</p>
              <div className="mt-2 font-mono text-[10px] text-slate-500">{res.payment_id} · modèle {res.model_version}</div>
              <Link to="/client" className="btn-primary mt-4 w-full">Retour au portefeuille</Link>
            </div>
          </div>
        )}
      </div>
      <details className="card h-fit border-dashed" data-testid="signal-simulator" open={typeof window !== "undefined" && window.innerWidth >= 1024}>
        <summary className="cursor-pointer text-xs font-bold tracking-wide text-slate-600 uppercase">Options de démo : simulateur de signaux</summary>
        <p className="mt-1 text-xs text-slate-500">En production, ces signaux viennent du téléphone. Ici on les choisit pour montrer le comportement du moteur.</p>
        <div className="mt-4 space-y-4 text-sm">
          <fieldset>
            <legend className="label">Appareil</legend>
            <label className="flex items-center gap-2"><input type="radio" checked={device === "usual"} onChange={() => setDevice("usual")} disabled={!payable} />
              Mon téléphone habituel <span className="text-xs text-slate-500">({me?.usual_device?.device_id ?? "—"})</span></label>
            <label className="flex items-center gap-2"><input type="radio" checked={device === "new"} onChange={() => setDevice("new")} disabled={!payable} data-testid="device-new" />
              Nouvel appareil jamais vu <span className="text-xs text-slate-500">({newDeviceId})</span></label>
          </fieldset>
          <fieldset>
            <legend className="label">Position</legend>
            <label className="flex items-center gap-2"><input type="radio" checked={pos === "merchant"} onChange={() => setPos("merchant")} disabled={!payable} /> Chez le commerçant</label>
            <label className="flex items-center gap-2"><input type="radio" checked={pos === "last"} onChange={() => setPos("last")} disabled={!payable} /> Ma dernière position connue</label>
            <label className="flex items-center gap-2"><input type="radio" checked={pos === "wilaya"} onChange={() => setPos("wilaya")} disabled={!payable} /> Une autre wilaya :
              <select className="input w-auto py-1" value={wilaya} onChange={(e) => { setWilaya(e.target.value); setPos("wilaya"); }} disabled={!payable}>
                {Object.keys(WILAYAS).map((w) => <option key={w}>{w}</option>)}</select></label>
            <label className="flex items-center gap-2"><input type="radio" checked={pos === "none"} onChange={() => setPos("none")} disabled={!payable} /> Position non partagée</label>
          </fieldset>
        </div>
      </details>
    </div>
  );
}

export default function Pay() { return <RequireRole role="payer"><PayInner /></RequireRole>; }
