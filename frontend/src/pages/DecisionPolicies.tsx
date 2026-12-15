import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { ModelMetrics } from "../api/types";
import { PageTitle } from "../components/MetricCards";
import { DataTable, EmptyState, Loaded } from "../components/ui";
import { dec, num, RULE_FR } from "../lib/format";
import { RequireRole } from "./guard";

/** Decision Policies : LECTURE SEULE. Seuils, bande REVIEW–BLOCK, rôle et précision mesurée de chaque règle.
 *  Toute modification passe par le Lab (candidat, contrôle automatique, validation humaine). */
const EFFECT: Record<string, string> = {
  BENEFICIARY_MISMATCH: "BLOCK",
  NEW_DEVICE_BURST: "REVIEW au 3ᵉ paiement en 1 h depuis un appareil récent, BLOCK dès le 5ᵉ",
  AMOUNT_EXTREME: "REVIEW (≥ 50 fois le montant habituel et ≥ 50 000 DZD)",
};
const ROLE: Record<string, [string, string]> = {
  bloquant: ["Garde-fou bloquant", "border-brand-200 bg-brand-50 text-brand-700"],
  politique: ["Règle de politique métier", "border-slate-400 bg-surface-2 text-slate-800"],
  signal: ["Signal non bloquant", "border-slate-300 bg-slate-100 text-slate-500"],
};

function Inner() {
  const [m, setM] = useState<ModelMetrics | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const load = useCallback(() => api<ModelMetrics>("/api/metrics/model").then((r) => { setM(r); setErr(null); }).catch((e) => setErr(e.message)), []);
  useEffect(() => { void load(); }, [load]);
  return (
    <div className="space-y-6">
      <PageTitle title="Decision Policies" sub="Seuils et règles actifs en production — lecture seule. Toute modification passe par le Fraud Intelligence Lab (candidat, contrôle automatique, validation humaine nominative)." />
      <Loaded data={m} error={err} onRetry={load} lines={8}>{(m) => {
        const r = m.metrics;
        if (!r) return <EmptyState title="Métriques du modèle indisponibles" />;
        const prod = r.systemes[r.production_system];
        const th = prod.seuils;
        const d = prod.test.decisions_par_label;
        const rows = Object.keys(r.regles.stats_validation).map((c) => {
          const role = !r.regles.garde_fous.includes(c) ? "signal" : r.regles.regles_de_politique.includes(c) ? "politique" : "bloquant";
          return { c, role, v: r.regles.stats_validation[c], t: r.regles.stats_test[c] };
        }).sort((a, b) => ["bloquant", "politique", "signal"].indexOf(a.role) - ["bloquant", "politique", "signal"].indexOf(b.role));
        return (<>
          {th && (
            <div className="card" data-testid="policy-thresholds">
              <h2 className="font-semibold">Seuils du modèle (choisis sur la validation, jours 43-50)</h2>
              <div className="mt-3 grid gap-4 sm:grid-cols-3">
                <div><div className="label">REVIEW si probabilité ≥</div><div className="font-mono text-2xl text-amber-700">{dec(th.review_threshold, 4)}</div></div>
                <div><div className="label">BLOCK si probabilité ≥</div><div className="font-mono text-2xl text-red-700">{dec(th.block_threshold, 2)}</div></div>
                <div><div className="label">Largeur de la bande REVIEW</div><div className="font-mono text-2xl">{((th.block_threshold - th.review_threshold) * 100).toFixed(1).replace(".", ",")} points</div></div>
              </div>
              <div className="relative mt-4 h-3 rounded-full bg-emerald-100">
                <div className="absolute inset-y-0 bg-amber-200" style={{ left: `${th.review_threshold * 100}%`, width: `${(th.block_threshold - th.review_threshold) * 100}%` }} />
                <div className="absolute inset-y-0 right-0 rounded-r-full bg-red-200" style={{ left: `${th.block_threshold * 100}%` }} />
              </div>
              <div className="mt-1 flex justify-between text-[10px] text-slate-500"><span>0 — AUTHORIZE</span><span>REVIEW</span><span>BLOCK — 1</span></div>
              <p className="note mt-3" data-testid="narrow-band">
                <strong>Bande étroite :</strong> sur le jeu de test synthétique, le modèle et les règles n'envoient que {num(d.REVIEW.fraude + d.REVIEW.legitime)} paiements en examen
                ({d.REVIEW.fraude} fraudes, {d.REVIEW.legitime} légitimes) contre {num(d.BLOCK.fraude + d.BLOCK.legitime)} blocages. La plupart des décisions sont donc binaires (autoriser / bloquer) ;
                le 60 000 DZD de la démo est en examen à cause de la règle de politique, pas du modèle.
              </p>
              <p className="mt-2 text-xs text-slate-500">Décision finale = la plus sévère entre le modèle (seuils ci-dessus) et les règles. Score affiché = max(probabilité du modèle, plancher du garde-fou).</p>
            </div>)}
          <div className="card" data-testid="policy-rules">
            <h2 className="font-semibold">Règles et rôle en production</h2>
            <p className="mb-3 text-xs text-slate-500">Précision = part des déclenchements qui sont des fraudes (étiquettes synthétiques). Un signal non bloquant est affiché à l'analyste mais n'impose aucune décision.</p>
            <DataTable rows={rows} rowKey={(x) => x.c} testid="policy-table" empty={<EmptyState title="Aucune règle" />}
              cols={[
                { h: "Règle", c: (x) => <><div className="text-sm">{RULE_FR[x.c] ?? x.c}</div><div className="font-mono text-[10px] text-slate-500">{x.c}</div></> },
                { h: "Rôle", c: (x) => <span className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold whitespace-nowrap uppercase ${ROLE[x.role][1]}`} data-testid={`role-${x.c}`}>{ROLE[x.role][0]}</span> },
                { h: "Effet", cls: "text-xs", c: (x) => (x.role === "signal" ? "aucun (affiché)" : EFFECT[x.c] ?? "—") },
                { h: "Validation", cls: "font-mono text-xs whitespace-nowrap", title: "déclenchements · précision", c: (x) => `${x.v.declenchements} · ${dec(x.v.precision, 2)}` },
                { h: "Test", cls: "font-mono text-xs whitespace-nowrap", title: "déclenchements · précision", c: (x) => `${x.t.declenchements} · ${dec(x.t.precision, 2)}` },
                { h: "Remarque", cls: "text-xs text-slate-600", c: (x) => x.c === "AMOUNT_EXTREME" ? `Règle de politique : ${x.v.fraudes} fraude sur ${x.v.declenchements} en validation, ${x.t.fraudes} sur ${x.t.declenchements} en test. Impose un examen humain, ce n'est pas une détection.`
                    : x.c === "MULE_FANIN" ? "Retirée des garde-fous en v1.1 : 30 fausses alertes de test sans fraude en plus. Détection des mules influencée par une fuite connue (distance)."
                    : x.c === "IMPOSSIBLE_TRAVEL" ? `${x.t.declenchements - x.t.fraudes} déclenchements à tort sur ${x.t.declenchements} en test : trop bruitée pour bloquer.`
                    : x.c === "BENEFICIARY_MISMATCH" ? "Encode exactement le mécanisme injecté : 100 % ne prouve rien sur des cas réels."
                    : x.c === "NEW_DEVICE_BURST" ? "Seul gain mesuré des règles : scénario « rafale lente » du Lab, construit à la limite de la règle." : "" },
              ]} />
          </div>
          <p className="text-xs text-slate-500">Origine : <code>models/production.json</code> (configuration v1.1) et <code>models/metrics_v1.json</code> (statistiques figées). Comparaison des configurations : <code>docs/ANALYSE_GARDE_FOUS.md</code>. Pour tester d'autres seuils : <Link className="text-brand-700 underline" to="/analyste/lab">Fraud Intelligence Lab</Link>.</p>
        </>);
      }}</Loaded>
    </div>
  );
}
export default function DecisionPolicies() { return <RequireRole role="analyst"><Inner /></RequireRole>; }
