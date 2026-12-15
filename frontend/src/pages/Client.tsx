import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { HardCaseOut, Me, SimulationResult, WalletHistory } from "../api/types";
import DecisionReceipt from "../components/DecisionReceipt";
import DecisionBadge, { ExtraStatus } from "../components/DecisionBadge";
import ExplanationPanel from "../components/ExplanationPanel";
import { ErrorBox, PageTitle } from "../components/MetricCards";
import { dt, dzd } from "../lib/format";
import { RequireRole } from "./guard";

type ScenarioKey = "courant" | "review" | "rafale" | "solde" | "qr_altere";
/** Scénarios de démo : ce que l'on fait et ce que les tests ont observé. Aucun résultat n'est garanti à l'avance :
 *  la décision est toujours calculée par le moteur au moment du paiement. */
const SCENARIOS: Record<ScenarioKey, { titre: string; etapes: string; attendu: string }> = {
  courant: { titre: "Paiement courant — 1 850 DZD", etapes: "Téléphone commerçant : saisir 1850 puis « Générer le QR ». Téléphone client : scanner le QR avec l'appareil photo, vérifier le résumé, confirmer.", attendu: "Observé dans les tests : AUTORISÉ (solde de démo débité, aucun vrai virement)." },
  review: { titre: "Montant extrême — 60 000 DZD", etapes: "Téléphone commerçant : saisir 60000. Téléphone client : scanner, confirmer.", attendu: "Observé dans les tests : EN EXAMEN, par la règle de politique « montant extrême » (0 fraude sur 5 déclenchements en validation et en test) ; le modèle seul aurait autorisé. Aucun débit." },
  rafale: { titre: "Rafale depuis un nouvel appareil", etapes: "Bouton ci-dessous : 8 petits paiements par le vrai flux (demande → jeton → confirmation) depuis un appareil jamais vu.", attendu: "Observé dans les tests : BLOQUÉ (sur base neuve, le 1er passe et les 7 suivants sont bloqués ; tous peuvent l'être si le client vient de payer)." },
  solde: { titre: "Solde insuffisant", etapes: "Changer de compte et choisir « Client solde faible » (500 DZD), puis payer un QR de 1 850 DZD.", attendu: "Observé dans les tests : refus pour solde insuffisant, aucun débit, événement d'audit dédié." },
  qr_altere: { titre: "QR dynamique altéré (simulation)", etapes: "Bouton ci-dessous : simulation étiquetée, même moteur que le vrai paiement, aucun paiement enregistré.", attendu: "Observé dans les tests : BLOQUÉ (règle « bénéficiaire différent » et modèle)." },
};

function ClientInner() {
  const [me, setMe] = useState<Me | null>(null);
  const [h, setH] = useState<WalletHistory | null>(null);
  const [hc, setHc] = useState<HardCaseOut | null>(null);
  const [busy, setBusy] = useState(false);
  const [scen, setScen] = useState<ScenarioKey>("courant");
  const [sim, setSim] = useState<SimulationResult | null>(null);
  const [simErr, setSimErr] = useState<string | null>(null);
  const runSim = async () => {
    setBusy(true); setSimErr(null); setSim(null);
    try { setSim(await api<SimulationResult>("/api/demo/simulations/qr-altere", { method: "POST" })); }
    catch (e) { setSimErr((e as Error).message); } finally { setBusy(false); }
  };
  const [err, setErr] = useState<string | null>(null);
  const load = async () => { setMe(await api<Me>("/api/me")); setH(await api<WalletHistory>("/api/wallet/history?limit=20")); };
  useEffect(() => { load().catch((e) => setErr(e.message)); }, []);

  const hardCase = async () => {
    setBusy(true); setErr(null);
    try { setHc(await api<HardCaseOut>("/api/demo/hard-case", { method: "POST" })); await load(); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };

  return (
    <div className="space-y-6">
      <PageTitle title={me?.display_name ?? "Client"} sub="Pour payer : scannez le QR du commerçant (ou ouvrez son lien), vérifiez commerçant et montant, puis confirmez." />
      <div className="grid gap-3 sm:grid-cols-3">
        <div className="card"><div className="label">Solde simulé</div><div className="text-3xl font-bold tabular-nums" data-testid="client-balance">{dzd(me?.wallet?.balance_centimes)}</div><div className="text-xs text-slate-500">{me?.wallet?.account_id}</div></div>
        <div className="card"><div className="label">Appareil habituel</div><div className="font-semibold">{me?.usual_device?.device_id ?? "—"}</div><div className="text-xs text-slate-500">{me?.usual_device?.device_os}</div></div>
        <div className="card"><div className="label">Wilaya</div><div className="font-semibold">{me?.home_wilaya}</div></div>
      </div>
      <div className="card" data-testid="scenario-panel">
        <label className="label" htmlFor="scenario-select">Scénario de démonstration</label>
        <select id="scenario-select" className="input" value={scen} onChange={(e) => setScen(e.target.value as ScenarioKey)} data-testid="scenario-select">
          {(Object.keys(SCENARIOS) as ScenarioKey[]).map((k) => <option key={k} value={k}>{SCENARIOS[k].titre}</option>)}</select>
        <p className="mt-3 text-sm text-slate-700">{SCENARIOS[scen].etapes}</p>
        <p className="mt-1 text-xs text-slate-500">{SCENARIOS[scen].attendu}</p>
      </div>
      {scen === "rafale" && (
      <div className="card">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-semibold">Cas difficile officiel : rafale de petits paiements depuis un nouvel appareil</h2>
            <p className="text-sm text-slate-600">Rejoue 8 petits paiements en quelques secondes depuis un appareil jamais vu, par le vrai flux (demande → jeton → confirmation → moteur).</p>
          </div>
          <button className="btn-primary" onClick={hardCase} disabled={busy} data-testid="hard-case">{busy ? "En cours…" : "Rejouer le cas difficile"}</button>
        </div>
        <div className="mt-3"><ErrorBox error={err} /></div>
        {hc && (
          <div className="mt-4" data-testid="hard-case-results">
            <p className="mb-2 text-xs text-slate-500">Commerçant {hc.merchant_id} · nouvel appareil {hc.new_device_id} · {hc.note}</p>
            <table className="w-full"><thead><tr><th className="th">#</th><th className="th">Montant</th><th className="th">Décision</th><th className="th">Raisons</th></tr></thead>
              <tbody>{hc.results.map((r, i) => (
                <tr key={r.payment_id} className="align-top"><td className="td">{i + 1}</td><td className="td tabular-nums">{dzd(r.amount_centimes)}</td>
                  <td className="td"><DecisionBadge decision={r.decision} /><ExtraStatus decision={r.decision} status={r.status} /></td>
                  <td className="td"><ExplanationPanel reasons={r.reasons.slice(0, 3)} compact /></td></tr>))}</tbody></table>
          </div>
        )}
      </div>)}
      {scen === "qr_altere" && (
      <div className="card" data-testid="simulation-card">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-semibold">Simulation : QR dynamique altéré <span className="ml-1 rounded border border-slate-400 bg-surface-2 px-1.5 py-0.5 text-[10px] font-semibold uppercase">simulation</span></h2>
            <p className="text-sm text-slate-600">Le QR présenté indique un compte bénéficiaire différent de celui du commerçant. Même moteur que le vrai paiement ; aucun paiement enregistré, aucun argent déplacé, aucune statistique live.</p>
          </div>
          <button className="btn-ghost" onClick={runSim} disabled={busy} data-testid="run-simulation">Lancer la simulation</button>
        </div>
        <div className="mt-3"><ErrorBox error={simErr} /></div>
        {sim && (
          <div className="mt-4 space-y-3" data-testid="simulation-result">
            <p className="text-xs text-slate-500">{sim.description} Compte du commerçant <span className="mono">{sim.compte_commercant}</span> · compte encodé dans le QR <span className="mono text-red-700">{sim.compte_beneficiaire_qr}</span> · {dzd(sim.amount_centimes)} · {sim.simulation_id}</p>
            <DecisionReceipt title="Reçu de décision (simulation)" decision={sim.decision}
              sb={{ enregistre: true, score_affiche: sim.score, probabilite_modele: sim.probabilite_modele, seuil_review: sim.seuil_review,
                    seuil_block: sim.seuil_block, garde_fous_plancher: sim.garde_fous_plancher, decision: sim.decision, features: null }} />
            <ExplanationPanel reasons={sim.reasons} />
          </div>)}
      </div>)}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card"><h2 className="mb-2 font-semibold">Mes paiements (démo en direct)</h2>
          <table className="w-full"><thead><tr><th className="th">Date</th><th className="th">Commerçant</th><th className="th">Montant</th><th className="th">Décision</th></tr></thead>
            <tbody>{h?.live_payments.map((p) => (<tr key={p.id}><td className="td text-xs">{dt(p.created_at)}</td><td className="td">{p.merchant_id}</td>
              <td className="td tabular-nums">{dzd(p.amount_centimes)}</td><td className="td"><DecisionBadge decision={p.decision} /><ExtraStatus decision={p.decision} status={p.status} /></td></tr>))}</tbody></table>
          {h && h.live_payments.length === 0 && <p className="text-sm text-slate-500">Aucun paiement en direct pour l'instant.</p>}
        </div>
        <div className="card"><h2 className="mb-2 font-semibold">Grand livre de mon portefeuille</h2>
          <table className="w-full"><thead><tr><th className="th">Date</th><th className="th">Mouvement</th><th className="th">Solde après</th></tr></thead>
            <tbody>{h?.entries.map((e, i) => (<tr key={i}><td className="td text-xs">{dt(e.created_at)}</td>
              <td className={`td tabular-nums ${e.delta_centimes < 0 ? "text-red-700" : "text-emerald-700"}`}>{dzd(e.delta_centimes)}</td>
              <td className="td tabular-nums">{dzd(e.balance_after_centimes)}</td></tr>))}</tbody></table>
          {h && h.entries.length === 0 && <p className="text-sm text-slate-500">Aucun mouvement : seuls les paiements autorisés déplacent de l'argent.</p>}
        </div>
      </div>
    </div>
  );
}

export default function Client() { return <RequireRole role="payer"><ClientInner /></RequireRole>; }
