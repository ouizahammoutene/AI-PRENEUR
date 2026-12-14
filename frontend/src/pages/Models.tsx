import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { ModelMetrics } from "../api/types";
import ModelCompare from "../components/ModelCompare";
import { ErrorBox, PageTitle } from "../components/MetricCards";
import PRCurve from "../components/PRCurve";
import { dec, FAMILY_FR, num, pct } from "../lib/format";
import { RequireRole } from "./guard";

function ModelsInner() {
  const [m, setM] = useState<ModelMetrics | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api<ModelMetrics>("/api/metrics/model").then(setM).catch((e) => setErr(e.message)); }, []);
  if (!m) return <ErrorBox error={err} />;
  const r = m.metrics;
  const prod = r.systemes[r.production_system];
  const cm = prod.test.matrice_confusion;
  const th = prod.seuils!;
  const prodReg = m.registry.find((x) => x.status === "production");
  return (
    <div className="space-y-6">
      <PageTitle title={`Modèle qrs-${r.backend}-${r.version}`} sub={<>Promu en production par <strong>{prodReg?.approved_by ?? "—"}</strong> · entraîné sur les jours 1–42, seuils choisis sur 43–50, évalué sur 51–60.</>} />
      {prodReg && prodReg.version !== `qrs-${r.backend}-${r.version}` && (
        <div className="rounded-lg border border-violet-300 bg-violet-50 px-4 py-2 text-sm text-violet-900" data-testid="prod-differs">
          Production actuelle : <strong>{prodReg.version}</strong> (seuils / garde-fous modifiés via le Lab, validée par {prodReg.approved_by}). Les métriques ci-dessous sont celles du modèle d'origine {`qrs-${r.backend}-${r.version}`} ; celles du candidat promu sont dans le Lab.
        </div>)}
      <div className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900" data-testid="synthetic-warning">
        <strong>Données synthétiques.</strong> {r.avertissement} Les fraudes ont été injectées par notre propre générateur : ces chiffres mesurent l'adéquation à nos hypothèses, pas une performance réelle.
      </div>
      <div className="card">
        <h2 className="mb-1 font-semibold">Comparaison sur le jeu de test</h2>
        <p className="mb-3 text-xs text-slate-500">« Signalé » = REVIEW ou BLOCK. {num(r.donnees.par_split.test.fraudes)} fraudes sur {num(r.donnees.par_split.test.transactions)} paiements de test.</p>
        <ModelCompare systems={r.systemes} production={r.production_system} />
      </div>
      <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
        <div className="card">
          <h2 className="mb-1 font-semibold">Courbe précision-rappel (test)</h2>
          <p className="mb-2 text-xs text-slate-500">Chaque point de la courbe est un seuil possible ; le point plein est le seuil retenu (choisi sur la validation).</p>
          <PRCurve systems={r.systemes} show={[r.production_system, "xgboost_seul", "hgb_seul"].filter((k) => r.systemes[k])} />
        </div>
        <div className="card">
          <h2 className="mb-2 font-semibold">Matrice de confusion (production, test)</h2>
          <table className="w-full text-center text-sm" data-testid="confusion"><thead><tr><th className="th"></th><th className="th">Signalé</th><th className="th">Autorisé</th></tr></thead>
            <tbody>
              <tr><td className="td text-left font-semibold">Fraude</td><td className="td bg-emerald-50 text-lg font-bold">{num(cm.vrai_fraude.signale)}</td><td className="td bg-red-50 text-lg font-bold">{num(cm.vrai_fraude.autorise)}</td></tr>
              <tr><td className="td text-left font-semibold">Légitime</td><td className="td bg-amber-50 text-lg font-bold">{num(cm.vrai_legitime.signale)}</td><td className="td text-lg font-bold">{num(cm.vrai_legitime.autorise)}</td></tr>
            </tbody></table>
          <div className="mt-3 space-y-1 text-xs text-slate-600">
            <div>Fraudes signalées (examen ou blocage) : <strong>{num(prod.test.fraudes_signalees)}</strong></div>
            <div>Légitimes signalés à tort : <strong>{num(prod.test.legitimes_signales_a_tort)}</strong> ({pct(prod.test.taux_fausses_alertes, 2)} des légitimes)</div>
            <div>Seuils : REVIEW ≥ {dec(th.review_threshold, 3)}, BLOCK ≥ {dec(th.block_threshold, 3)}</div>
            <div>Politique : alertes ≤ {pct(th.policy.max_alert_rate)} ; précision des BLOCK ≥ {pct(th.policy.block_min_precision, 0)} (validation)</div>
          </div>
        </div>
      </div>
      <div className="card">
        <h2 className="mb-1 font-semibold">Compromis : fraudes manquées contre fausses alertes</h2>
        <p className="mb-3 text-sm text-slate-600">Baisser le seuil attrape plus de fraudes mais dérange plus de clients légitimes (et charge les analystes) ; le monter fait l'inverse. Tableau d'<strong>illustration</strong> sur le test — le seuil retenu a été fixé sur la validation.</p>
        <table className="w-full" data-testid="operating-points"><thead><tr><th className="th">Seuil REVIEW</th><th className="th">Fraudes signalées</th><th className="th">Fraudes manquées</th><th className="th">Légitimes signalés à tort</th><th className="th">Précision</th><th className="th">Rappel</th></tr></thead>
          <tbody>{r.points_de_fonctionnement_test.map((o, i) => (
            <tr key={i} className={o.retenu ? "bg-brand-50 font-semibold" : ""}><td className="td">{dec(o.seuil_review, 2)}{o.retenu ? " (retenu)" : ""}</td>
              <td className="td">{o.fraudes_signalees}</td><td className="td">{o.fraudes_manquees}</td><td className="td">{o.legitimes_signales_a_tort}</td>
              <td className="td">{dec(o.precision)}</td><td className="td">{dec(o.rappel)}</td></tr>))}</tbody></table>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card">
          <h2 className="mb-2 font-semibold">Par famille de fraude (production, test)</h2>
          <table className="w-full" data-testid="families"><thead><tr><th className="th">Famille</th><th className="th">Tx</th><th className="th">Rappel</th><th className="th">Attaques détectées</th></tr></thead>
            <tbody>{Object.entries(prod.test_par_famille).map(([f, v]) => (
              <tr key={f}><td className="td">{FAMILY_FR[f] ?? f}{v.reservee_au_test && <span className="ml-1 rounded bg-slate-200 px-1 text-[10px] uppercase">jamais vue</span>}</td>
                <td className="td">{v.transactions}</td><td className="td whitespace-nowrap">{pct(v.rappel_transactions)}</td><td className="td">{v.attaques_detectees}/{v.attaques}</td></tr>))}</tbody></table>
        </div>
        <div className="card">
          <h2 className="mb-2 font-semibold">Légitimes difficiles (production, test)</h2>
          <table className="w-full"><thead><tr><th className="th">Type</th><th className="th">Tx</th><th className="th">Signalés à tort</th></tr></thead>
            <tbody>{Object.entries(prod.test_legitimes_difficiles).map(([t, v]) => (
              <tr key={t}><td className="td">{FAMILY_FR[t] ?? t}</td><td className="td">{v.transactions}</td><td className="td whitespace-nowrap">{v.signales_a_tort} ({pct(v.taux_signales)})</td></tr>))}</tbody></table>
        </div>
      </div>
      <div className="card">
        <h2 className="mb-1 font-semibold">Règles métier</h2>
        <p className="mb-3 text-xs text-slate-500">{r.regles.critere}. Les autres règles sont affichées comme signaux non bloquants.</p>
        <table className="w-full"><thead><tr><th className="th">Règle</th><th className="th">Déclenchements (val)</th><th className="th">Précision (val)</th><th className="th">Déclenchements (test)</th><th className="th">Précision (test)</th><th className="th">Rôle</th></tr></thead>
          <tbody>{Object.entries(r.regles.stats_validation).map(([c, v]) => {
            const t = r.regles.stats_test[c];
            const role = r.regles.regles_de_politique.includes(c) ? "garde-fou (politique)" : r.regles.garde_fous.includes(c) ? "garde-fou" : "signal";
            return <tr key={c}><td className="td font-mono text-xs">{c}</td><td className="td">{v.declenchements}</td><td className="td">{dec(v.precision, 2)}</td>
              <td className="td">{t.declenchements}</td><td className="td">{dec(t.precision, 2)}</td><td className="td">{role}</td></tr>;
          })}</tbody></table>
      </div>
      <div className="card text-sm">
        <h2 className="mb-2 font-semibold">Limites</h2>
        <ul className="list-disc space-y-1 pl-5 text-slate-700">
          <li>Données et fraudes entièrement synthétiques ; une seule graine, pas d'intervalle de confiance.</li>
          <li>Peu d'attaques par famille dans le test (par exemple 3 campagnes de mule) : les pourcentages par famille sont fragiles.</li>
          <li>Famille « trajet impossible », jamais vue à l'entraînement : seule une partie est attrapée — le modèle généralise mal à un mécanisme nouveau.</li>
          <li>La règle « bénéficiaire différent » code exactement le mécanisme injecté : son score parfait ne prouve rien sur des cas réels.</li>
          <li>Ici, les garde-fous ajoutent des fausses alertes (nouveaux commerces populaires) sans attraper plus de fraudes que XGBoost seul.</li>
        </ul>
      </div>
    </div>
  );
}
export default function Models() { return <RequireRole role="analyst"><ModelsInner /></RequireRole>; }
