import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Candidate, LabMeta, LabRun, LabRuns, ModelMetrics } from "../api/types";
import GateResult from "../components/GateResult";
import { ErrorBox, PageTitle } from "../components/MetricCards";
import { ErrorState, Skeleton } from "../components/ui";
import KnownLeak from "../components/KnownLeak";
import ScenarioResultsTable from "../components/ScenarioResultsTable";
import ThresholdPanel from "../components/ThresholdPanel";
import { dec, dt, dzd, FAMILY_FR, pct, RULE_FR, SYSTEM_FR } from "../lib/format";
import { RequireRole } from "./guard";

const SYS_ORDER = ["regles_seules", "hgb_seul", "xgboost_seul", "production", "candidat"];

/** Verdict du scénario, en tête : règle explicite sur la part d'attaques détectées par la production
 *  (familles injectées par le scénario). ≥ 90 % : tient · 50-90 % : partiel · < 50 % : échec. */
function ScenarioVerdict({ rep, families, runId, createdAt, stored }: { rep: NonNullable<LabRun["report"]>; families: string[]; runId: number; createdAt: string; stored: boolean }) {
  const prod = rep.systemes.production, xgb = rep.systemes.xgboost_seul;
  const fams = families.filter((f) => prod.par_famille[f]);
  const att = fams.reduce((a, f) => a + prod.par_famille[f].attaques_detectees, 0);
  const tot = fams.reduce((a, f) => a + prod.par_famille[f].attaques, 0);
  const attX = xgb ? fams.reduce((a, f) => a + (xgb.par_famille[f]?.attaques_detectees ?? 0), 0) : null;
  const ratio = tot ? att / tot : 0;
  const [label, cls] = ratio >= 0.9 ? ["La production tient", "text-emerald-700"] : ratio >= 0.5 ? ["Détection partielle", "text-amber-700"] : ["Échec de détection", "text-red-700"];
  return (
    <div className="card border-brand-200" data-testid="scenario-verdict">
      <div className="text-[11px] font-semibold tracking-wide text-slate-500 uppercase">Verdict du scénario — {rep.scenario_label}</div>
      <div className={`mt-1 text-2xl font-semibold ${cls}`}>{label}</div>
      <p className="mt-1 text-sm text-slate-700">
        Production : <span className="mono">{att}/{tot}</span> attaques détectées ({Math.round(ratio * 100)} %), rappel par transaction <span className="mono">{pct(prod.metriques.recall, 1)}</span>,
        {" "}<span className="mono">{prod.metriques.legitimes_signales_a_tort}</span> fausses alertes.
        {attX !== null && <> XGBoost seul : <span className="mono">{attX}/{tot}</span> attaques.</>}
      </p>
      <p className="mt-1 text-[11px] text-slate-500">Règle du verdict : ≥ 90 % des attaques détectées = tient ; 50 à 90 % = partiel ; moins de 50 % = échec. Données synthétiques, petits effectifs.
        {stored ? ` Résultat stocké : exécution #${runId} du ${dt(createdAt)} (relancer pour recalculer).` : ` Exécution #${runId}.`}</p>
    </div>
  );
}

function LabInner() {
  const [meta, setMeta] = useState<LabMeta | null>(null);
  const [runs, setRuns] = useState<LabRuns | null>(null);
  const [reg, setReg] = useState<ModelMetrics["registry"]>([]);
  const [scenario, setScenario] = useState("reference");
  const [useCand, setUseCand] = useState(false);
  const [cand, setCand] = useState<Candidate>({ review_threshold: 0.23, block_threshold: 0.27, floor_rules: [] });
  const [run, setRun] = useState<LabRun | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [restoreName, setRestoreName] = useState("");

  const [stored, setStored] = useState(false);
  const openRun = async (id: number, isStored: boolean) => {
    const r = await api<LabRun>(`/api/lab/runs/${id}`);
    setRun(r); setScenario(r.scenario); setStored(isStored);
  };
  const loadAll = async (openLatest = false) => {
    const m = await api<LabMeta>("/api/lab/scenarios");
    setMeta(m);
    const rs = await api<LabRuns>("/api/lab/runs");
    setRuns(rs);
    if (openLatest && rs.runs.length) await openRun(rs.runs[0].id, true);   // runs déjà stockés affichés par défaut
    setReg((await api<ModelMetrics>("/api/metrics/model")).registry);
    return m;
  };
  useEffect(() => {
    loadAll(true).then((m) => { if (m.production) setCand({ review_threshold: +m.production.review_threshold.toFixed(2), block_threshold: +m.production.block_threshold.toFixed(2), floor_rules: m.production.floor_rules }); })
      .catch((e) => setErr(e.message));
  }, []);

  const launch = async () => {
    setBusy(true); setErr(null);
    try {
      const r = await api<LabRun>("/api/lab/runs", { method: "POST", body: { scenario, candidate: useCand ? cand : null } });
      setRun(r); setStored(false); await loadAll();
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  const chooseScenario = async (s: string) => {
    setScenario(s);
    const last = runs?.runs.find((x) => x.scenario === s && !x.candidate);
    if (last) await openRun(last.id, true).catch((e) => setErr((e as Error).message));
    else setRun(null);
  };
  const promote = async (approved_by: string) => {
    if (!run) return;
    setErr(null);
    try {
      await api(`/api/lab/runs/${run.id}/promote`, { method: "POST", body: { approved_by, confirm: true } });
      setRun(await api<LabRun>(`/api/lab/runs/${run.id}`)); await loadAll();
    } catch (e) { setErr((e as Error).message); }
  };
  const restore = async (version: string) => {
    setErr(null);
    try { await api("/api/lab/restore", { method: "POST", body: { version, approved_by: restoreName, confirm: true } }); await loadAll(); }
    catch (e) { setErr((e as Error).message); }
  };
  if (!meta) return err ? <ErrorState error={err} /> : <Skeleton lines={6} />;
  const scn = meta.scenarios.find((s) => s.name === scenario)!;
  const rep = run?.report;
  const famSystems = rep ? SYS_ORDER.filter((k) => rep.systemes[k]) : [];
  const families = rep ? Object.keys(rep.systemes.production.par_famille) : [];

  return (
    <div className="space-y-6">
      <PageTitle title="Fraud Intelligence Lab" sub="Notre moteur est-il fiable ? Environnement d'expérimentation séparé du paiement : rejoue des scénarios de fraude sur le même pipeline que la production (mêmes features, règles et modèles, sans ré-entraînement). Rien n'est modifié en production sans validation humaine." />
      <KnownLeak />
      <div className="note text-sm">Données synthétiques : les scénarios sont produits par notre générateur. Les résultats mesurent la robustesse face à nos hypothèses, pas face à de vrais fraudeurs.</div>
      <ErrorBox error={err} />
      <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
        <div className="space-y-4">
          <div className="card">
            <label className="label" htmlFor="scenario">Scénario</label>
            <select id="scenario" className="input" value={scenario} onChange={(e) => void chooseScenario(e.target.value)} data-testid="lab-scenario">
              {meta.scenarios.map((s) => <option key={s.name} value={s.name}>{s.label}</option>)}</select>
            <p className="mt-2 text-xs text-slate-600">{scn.description}</p>
            <p className="mt-1 text-xs text-slate-400">Attaques injectées (jours 51-60) : {Object.entries(scn.counts).map(([k, v]) => `${FAMILY_FR[k] ?? k} × ${v}`).join(", ")}</p>
            <label className="mt-4 flex items-center gap-2 text-sm font-semibold"><input type="checkbox" checked={useCand} onChange={(e) => setUseCand(e.target.checked)} data-testid="use-candidate" /> Tester un candidat (seuils / garde-fous)</label>
            {useCand && <div className="mt-3"><ThresholdPanel value={cand} onChange={setCand} rules={meta.rules} /></div>}
            <button className="btn-primary mt-4 w-full" onClick={launch} disabled={busy} data-testid="lab-run">{busy ? "Rejeu en cours… (≈ 10-20 s la première fois)" : "Lancer le rejeu"}</button>
          </div>
          <div className="card text-sm">
            <h3 className="font-semibold">Production actuelle</h3>
            {meta.production && <div className="mt-1 text-xs text-slate-600" data-testid="lab-prod">
              <div><strong>{meta.production.version}</strong>{meta.production.derived_from ? ` (dérivé de ${meta.production.derived_from} via le Lab)` : ""}</div>
              <div>REVIEW ≥ {dec(meta.production.review_threshold, 3)} · BLOCK ≥ {dec(meta.production.block_threshold, 3)}</div>
              <div>Garde-fous : {meta.production.floor_rules.map((r) => RULE_FR[r] ?? r).join(", ")}</div></div>}
            {reg.filter((r) => r.status !== "production").length > 0 && (
              <div className="mt-3 space-y-2 border-t border-slate-100 pt-2">
                <div className="text-xs font-semibold text-slate-500 uppercase">Revenir à une version (validation humaine)</div>
                <input className="input py-1" placeholder="Nom de la personne qui valide" value={restoreName} onChange={(e) => setRestoreName(e.target.value)} />
                {reg.filter((r) => r.status !== "production").map((r) => (
                  <button key={r.version} className="btn-ghost w-full py-1 text-xs" disabled={restoreName.trim().length < 3}
                    onClick={() => void restore(r.version)} data-testid={`restore-${r.version}`}>Restaurer {r.version}</button>))}
              </div>)}
          </div>
        </div>
        <div className="min-w-0 space-y-4">
          {!rep && <div className="card text-sm text-slate-500">Choisissez un scénario et lancez le rejeu. Les résultats précédents sont dans la matrice de robustesse ci-dessous.</div>}
          {rep && (<>
            <ScenarioVerdict rep={rep} families={Object.keys(scn.counts)} runId={run!.id} createdAt={run!.created_at} stored={stored} />
            <div className="card overflow-x-auto">
              <h2 className="font-semibold">Exécution #{run!.id} — {rep.scenario_label}</h2>
              <p className="mb-3 text-xs text-slate-500">{rep.fraudes} fraudes sur {rep.transactions.toLocaleString("fr-FR")} paiements · {rep.avertissement}</p>
              <ScenarioResultsTable systems={rep.systemes} />
            </div>
            {run!.gate && <GateResult gate={run!.gate} promoted={run!.promoted_version} onPromote={promote} />}
            <div className="card overflow-x-auto">
              <h3 className="mb-2 font-semibold">Rappel par famille</h3>
              <table className="w-full"><thead><tr><th className="th">Famille</th>{famSystems.map((k) => <th key={k} className="th">{SYSTEM_FR[k] ?? k}</th>)}</tr></thead>
                <tbody>{families.map((f) => (<tr key={f}><td className="td">{FAMILY_FR[f] ?? f}</td>
                  {famSystems.map((k) => <td key={k} className="td whitespace-nowrap tabular-nums">{pct(rep.systemes[k].par_famille[f]?.rappel_transactions ?? 0)}</td>)}</tr>))}</tbody></table>
            </div>
            <div className="card overflow-x-auto" data-testid="error-analysis">
              <h3 className="font-semibold">Où le système échoue ({SYSTEM_FR[rep.analyse_erreurs.systeme]})</h3>
              <div className="mt-2 grid gap-4 md:grid-cols-2 text-sm">
                <div><div className="label">Fraudes manquées par famille ({rep.analyse_erreurs.fraudes_manquees})</div>
                  <ul>{Object.entries(rep.analyse_erreurs.fraudes_manquees_par_famille).map(([k, v]) => <li key={k}>{FAMILY_FR[k] ?? k} : <strong>{v}</strong></li>)}</ul>
                  {rep.analyse_erreurs.fraudes_manquees === 0 && <p className="text-slate-500">Aucune.</p>}</div>
                <div><div className="label">Fausses alertes par type de paiement légitime</div>
                  <ul>{Object.entries(rep.analyse_erreurs.fausses_alertes_par_type).map(([k, v]) => <li key={k}>{FAMILY_FR[k] ?? k} : <strong>{v}</strong></li>)}</ul></div>
              </div>
              {rep.analyse_erreurs.features_distinctives.length > 0 && (<>
                <div className="label mt-4">Ce qui distingue les fraudes manquées des fraudes attrapées</div>
                <table className="w-full"><thead><tr><th className="th">Feature</th><th className="th">Moyenne (manquées)</th><th className="th">Moyenne (attrapées)</th><th className="th">Écart standardisé</th></tr></thead>
                  <tbody>{rep.analyse_erreurs.features_distinctives.map((f) => <tr key={f.feature}><td className="td font-mono text-xs">{f.feature}</td><td className="td">{dec(f.manquees, 2)}</td><td className="td">{dec(f.attrapees, 2)}</td><td className="td">{dec(f.ecart_standardise, 2)}</td></tr>)}</tbody></table></>)}
              {rep.analyse_erreurs.exemples_manques.length > 0 && (<>
                <div className="label mt-4">Exemples de fraudes manquées</div>
                <table className="w-full"><thead><tr><th className="th">Transaction</th><th className="th">Famille</th><th className="th">Montant</th><th className="th">Appareil connu</th><th className="th">Paiements 1 h</th><th className="th">× habituel</th><th className="th">Distance (km)</th><th className="th">Signaux</th></tr></thead>
                  <tbody>{rep.analyse_erreurs.exemples_manques.map((x) => <tr key={x.tx_id}><td className="td text-xs">{x.tx_id}</td><td className="td text-xs">{FAMILY_FR[x.famille] ?? x.famille}</td>
                    <td className="td text-xs">{dzd(x.montant_centimes)}</td><td className="td text-xs">{x.appareil_connu ? "oui" : "non"}</td><td className="td text-xs">{x.paiements_1h}</td>
                    <td className="td text-xs">{x.montant_x_habituel}</td><td className="td text-xs">{x.distance_precedent_km}</td><td className="td text-xs">{x.signaux.join(" · ") || "aucun"}</td></tr>)}</tbody></table></>)}
            </div>
          </>)}
        </div>
      </div>
      {runs && Object.keys(runs.robustesse).length > 0 && (
        <div className="card overflow-x-auto" data-testid="robustness">
          <h2 className="font-semibold">Matrice de robustesse — rappel (fausses alertes) par scénario</h2>
          <p className="mb-3 text-xs text-slate-500">Dernière exécution de chaque scénario. Mêmes paiements légitimes partout : les fausses alertes varient peu ; c'est le rappel qui révèle les faiblesses.</p>
          <table className="w-full"><thead><tr><th className="th">Scénario</th>{SYS_ORDER.map((k) => <th key={k} className="th">{SYSTEM_FR[k] ?? k}</th>)}</tr></thead>
            <tbody>{Object.entries(runs.robustesse).map(([s, v]) => (
              <tr key={s}><td className="td">{meta.scenarios.find((x) => x.name === s)?.label ?? s}</td>
                {SYS_ORDER.map((k) => <td key={k} className={`td whitespace-nowrap tabular-nums ${v[k] && v[k].recall < 0.5 ? "bg-red-50 text-red-800" : ""}`}>
                  {v[k] ? <>{pct(v[k].recall, 0)} <span className="text-xs text-slate-400">({v[k].fp})</span></> : "—"}</td>)}</tr>))}</tbody></table>
        </div>)}
      {runs && runs.runs.length > 0 && (
        <div className="card overflow-x-auto">
          <h2 className="mb-2 font-semibold">Historique des exécutions</h2>
          <table className="w-full"><thead><tr><th className="th">#</th><th className="th">Date</th><th className="th">Scénario</th><th className="th">Candidat</th><th className="th">Contrôle</th><th className="th">Promu</th><th className="th"></th></tr></thead>
            <tbody>{runs.runs.map((r) => (<tr key={r.id}><td className="td">{r.id}</td><td className="td text-xs">{dt(r.created_at)}</td>
              <td className="td text-xs">{meta.scenarios.find((x) => x.name === r.scenario)?.label ?? r.scenario}</td>
              <td className="td text-xs">{r.candidate ? `REVIEW ${r.candidate.review_threshold} / BLOCK ${r.candidate.block_threshold} · ${r.candidate.floor_rules.length} garde-fous` : "—"}</td>
              <td className="td text-xs">{r.gate_passed === null ? "—" : r.gate_passed ? "réussi" : "échec"}</td><td className="td text-xs">{r.promoted_version ?? ""}</td>
              <td className="td"><button className="text-xs text-brand-700 underline" onClick={() => void openRun(r.id, true)}>Ouvrir</button></td></tr>))}</tbody></table>
        </div>)}
    </div>
  );
}
export default function Lab() { return <RequireRole role="analyst"><LabInner /></RequireRole>; }
