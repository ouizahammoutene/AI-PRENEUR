import { Link } from "react-router-dom";
import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { ModelMetrics } from "../api/types";
import CostSimulator from "../components/CostSimulator";
import KnownLeak from "../components/KnownLeak";
import ModelCompare from "../components/ModelCompare";
import { PageTitle } from "../components/MetricCards";
import { ErrorState, Skeleton } from "../components/ui";
import PRCurve from "../components/PRCurve";
import { dec, FAMILY_FR, num, pct, RULE_FR } from "../lib/format";
import { RequireRole } from "./guard";

function ModelsInner() {
  const [m, setM] = useState<ModelMetrics | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api<ModelMetrics>("/api/metrics/model").then(setM).catch((e) => setErr(e.message)); }, []);
  if (!m) return err ? <ErrorState error={err} /> : <Skeleton lines={8} />;
  const r = m.metrics;
  const prod = r.systemes[r.production_system];
  const cm = prod.test.matrice_confusion;
  const th = prod.seuils!;
  const prodReg = m.registry.find((x) => x.status === "production");
  return (
    <div className="space-y-6">
      <PageTitle title={`Model Performance — modèle qrs-${r.backend}-${r.version}${r.configuration ? " · configuration v1.1" : ""}`} sub={<>Promu en production par <strong>{prodReg?.approved_by ?? "—"}</strong> · entraîné sur les jours 1–42, seuils choisis sur 43–50, évalué sur 51–60.</>} />
      <div className="card border-brand-200 text-sm" data-testid="limits">
        <h2 className="mb-2 font-semibold">Limites — à lire avant les chiffres</h2>
        <ul className="list-disc space-y-1 pl-5 text-slate-700">
          <li>Données et fraudes entièrement synthétiques ; une seule graine, pas d'intervalle de confiance.</li>
          <li>Peu d'attaques par famille dans le test (par exemple 3 campagnes de mule) : les pourcentages par famille sont fragiles.</li>
          <li>Famille « trajet impossible », jamais vue à l'entraînement : seule une partie est attrapée — le modèle généralise mal à un mécanisme nouveau.</li>
          <li>La règle « bénéficiaire différent » code exactement le mécanisme injecté : son score parfait ne prouve rien sur des cas réels.</li>
          <li>Sur le test, les garde-fous n'attrapent aucune fraude de plus que XGBoost seul ; leur intérêt mesuré se limite au scénario « rafale lente » du Lab, construit à la limite de la règle.</li>
          <li>Fuite connue : aucun paiement légitime n'a lieu à plus de 0,71 km du commerçant ; toutes les transactions de mule sont au-delà. Le 100 % sur les mules mesure cet artefact du générateur.</li>
          <li>Aucune règle ni aucun modèle ici ne détecte l'ingénierie sociale (le client paie lui-même, depuis son appareil).</li>
          <li>Trajets impossibles : rappel de {pct(prod.test_par_famille.impossible_travel?.rappel_transactions ?? 0)} sur le test ({Math.round((prod.test_par_famille.impossible_travel?.rappel_transactions ?? 0) * (prod.test_par_famille.impossible_travel?.transactions ?? 0))} transactions sur {prod.test_par_famille.impossible_travel?.transactions ?? "—"}, {prod.test_par_famille.impossible_travel?.attaques_detectees ?? "—"} attaques sur {prod.test_par_famille.impossible_travel?.attaques ?? "—"}). La règle « trajet impossible » s'est déclenchée {r.regles.stats_test.IMPOSSIBLE_TRAVEL?.declenchements ?? "—"} fois, dont {(r.regles.stats_test.IMPOSSIBLE_TRAVEL?.declenchements ?? 0) - (r.regles.stats_test.IMPOSSIBLE_TRAVEL?.fraudes ?? 0)} à tort : c'est un signal non bloquant, pas un garde-fou.</li>
        </ul>
      </div>
      <KnownLeak />
      {r.configuration && (
        <div className="rounded-lg border border-brand-200 bg-brand-50 px-4 py-3 text-sm text-slate-800" data-testid="configuration">
          <div className="font-semibold">Configuration de production : {r.configuration.nom}</div>
          <div className="mt-1">Décision d'équipe ({r.configuration.decision.decide_par}) : modèle <strong>non réentraîné</strong>, seuils <strong>inchangés</strong>. Seules les règles qui imposent une décision changent.</div>
          <div className="mt-1">Garde-fous bloquants : {r.regles.garde_fous.map((c) => RULE_FR[c] ?? c).join(" · ")}. Signal non bloquant (affiché à l'analyste, n'impose rien) : {(r.regles.signaux_non_bloquants ?? []).map((c) => RULE_FR[c] ?? c).join(" · ") || "—"}.</div>
          <div className="mt-1 text-xs text-slate-600">« Montant extrême » est un garde-fou <strong>métier</strong> (plafond par rapport aux habitudes du client), pas une règle performante : {r.regles.stats_validation.AMOUNT_EXTREME?.fraudes ?? "—"} fraude sur {r.regles.stats_validation.AMOUNT_EXTREME?.declenchements ?? "—"} déclenchements en validation, {r.regles.stats_test.AMOUNT_EXTREME?.fraudes ?? "—"} sur {r.regles.stats_test.AMOUNT_EXTREME?.declenchements ?? "—"} en test. Il signale un paiement atypique ; il ne détecte pas l'ingénierie sociale. La configuration initiale reste affichée pour comparaison. Le fichier figé <code>metrics_v1.json</code> liste encore « Compte mule » parmi les garde-fous : c'est la configuration de l'entraînement ; la production applique <code>production.json</code>.</div>
        </div>)}
      {prodReg && prodReg.version !== `qrs-${r.backend}-${r.version}` && (
        <div className="note text-sm" data-testid="prod-differs">
          Production actuelle : <strong>{prodReg.version}</strong> (seuils / garde-fous modifiés via le Lab, validée par {prodReg.approved_by}). Les métriques ci-dessous sont celles du modèle d'origine {`qrs-${r.backend}-${r.version}`} ; celles du candidat promu sont dans le Lab.
        </div>)}
      <div className="note text-sm" data-testid="synthetic-warning">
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
      <CostSimulator systems={r.systemes} order={[r.production_system, ...(r.systeme_initial ? [r.systeme_initial] : []), "xgboost_seul", "hgb_seul", "regles_seules"]} />
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card">
          <h2 className="mb-1 font-semibold">Par famille de fraude (production, test)</h2>
          <p className="mb-2 text-xs text-slate-500">Moins de 10 attaques : effectif trop faible, aucune conclusion.</p>
          <div className="mb-2"><KnownLeak /></div>
          <table className="w-full" data-testid="families"><thead><tr><th className="th">Famille</th><th className="th">Tx</th><th className="th">Rappel</th><th className="th">Attaques détectées</th></tr></thead>
            <tbody>{Object.entries(prod.test_par_famille).map(([f, v]) => (
              <tr key={f}><td className="td">{FAMILY_FR[f] ?? f}{f === "mule_fanin" && <KnownLeak compact />}{v.reservee_au_test && <span className="ml-1 rounded bg-slate-200 px-1 text-[10px] uppercase">jamais vue</span>}</td>
                <td className="td">{v.transactions}</td><td className="td whitespace-nowrap">{pct(v.rappel_transactions)}</td><td className="td">{v.attaques_detectees}/{v.attaques}{v.attaques < 10 && <span className="ml-1 text-[10px] text-slate-500">(effectif faible)</span>}</td></tr>))}</tbody></table>
        </div>
        <div className="card">
          <h2 className="mb-2 font-semibold">Légitimes difficiles (production, test)</h2>
          <table className="w-full"><thead><tr><th className="th">Type</th><th className="th">Tx</th><th className="th">Signalés à tort</th></tr></thead>
            <tbody>{Object.entries(prod.test_legitimes_difficiles).map(([t, v]) => (
              <tr key={t}><td className="td">{FAMILY_FR[t] ?? t}</td><td className="td">{v.transactions}</td><td className="td whitespace-nowrap">{v.signales_a_tort} ({pct(v.taux_signales)})</td></tr>))}</tbody></table>
        </div>
      </div>
      <div className="card text-sm" data-testid="rules-link">
        <h2 className="mb-1 font-semibold">Règles et seuils</h2>
        <p className="text-slate-600">Le rôle de chaque règle (garde-fou bloquant, règle de politique, signal non bloquant), sa précision mesurée et la bande REVIEW–BLOCK sont dans <Link className="text-brand-700 underline" to="/analyste/politiques">Decision Policies</Link> (lecture seule).</p>
      </div>
    </div>
  );
}
export default function Models() { return <RequireRole role="analyst"><ModelsInner /></RequireRole>; }
