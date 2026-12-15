import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { Bucket, Reports } from "../api/types";
import { ErrorBox, PageTitle, Stat } from "../components/MetricCards";
import { usePolling } from "../hooks/usePolling";
import { dec, dzd, num, STATUS_FR } from "../lib/format";
import { RequireRole } from "./guard";

function BucketCard({ title, b, tone, def, testid }: { title: string; b: Bucket; tone: "red" | "emerald" | "amber"; def: string; testid: string }) {
  return <Stat testid={testid} label={title} value={num(b.total)} tone={tone}
    hint={<>{b.REVIEW} en examen · {b.BLOCK} bloqués · {dzd(b.montant_centimes)}<br />{def}</>} />;
}

function DashboardInner() {
  const [r, setR] = useState<Reports | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const load = () => api<Reports>("/api/analyst/reports").then(setR).catch((e) => setErr(e.message));
  useEffect(() => { void load(); }, []);
  usePolling(load, 4000, true);
  if (!r) return <ErrorBox error={err} />;
  const byDec = (d: string) => r.paiements_en_direct.filter((x) => x.decision === d).reduce((a, x) => a + x.n, 0);
  const sim = r.simule.fraudes_confirmees.total + r.simule.fausses_alertes.total;
  return (
    <div className="space-y-6">
      <PageTitle title="Investigation Center — tableau de bord et rapports" sub={<>{r.definitions.regle} Les verdicts proviennent de décisions humaines ; les verdicts simulés sont comptés à part.</>} />
      <section>
        <h2 className="mb-2 text-sm font-semibold text-slate-500 uppercase">Paiements en direct (démo)</h2>
        <div className="grid gap-4 sm:grid-cols-4">
          <Stat label="Autorisés" value={num(byDec("AUTHORIZE"))} tone="emerald" />
          <Stat label="En examen (REVIEW)" value={num(byDec("REVIEW"))} tone="amber" />
          <Stat label="Bloqués (BLOCK)" value={num(byDec("BLOCK"))} tone="red" />
          <Stat label="Alertes" value={num(r.alertes_total)} hint={<Link className="text-brand-700 underline" to="/analyste/file">Ouvrir la file de revue</Link>} />
        </div>
      </section>
      <section>
        <h2 className="mb-2 text-sm font-semibold text-slate-500 uppercase">Alertes qualifiées par un analyste — présentées séparément</h2>
        <div className="grid gap-4 sm:grid-cols-3">
          <BucketCard testid="bucket-confirmed" title="Fraudes confirmées" b={r.humain.fraudes_confirmees} tone="red" def={r.definitions.fraudes_confirmees} />
          <BucketCard testid="bucket-false" title="Fausses alertes" b={r.humain.fausses_alertes} tone="emerald" def={r.definitions.fausses_alertes} />
          <BucketCard testid="bucket-pending" title="En attente" b={r.humain.en_attente} tone="amber" def={r.definitions.en_attente} />
        </div>
        {sim > 0 && <p className="mt-2 rounded-lg bg-slate-100 px-3 py-2 text-xs text-slate-600">Verdicts SIMULÉS (script de démo, non humains) : {r.simule.fraudes_confirmees.total} « fraude » et {r.simule.fausses_alertes.total} « légitime » — exclus des chiffres ci-dessus.</p>}
      </section>
      {r.evaluation_hors_ligne && (
        <section className="card border-dashed">
          <h2 className="font-semibold">Évaluation hors ligne du modèle (jeu de test)</h2>
          <p className="text-xs text-slate-500">{r.evaluation_hors_ligne.source}. Ce ne sont pas des performances réelles.</p>
          <div className="mt-3 grid gap-4 sm:grid-cols-5 text-sm">
            <div><div className="label">Fraudes signalées</div><strong className="text-xl">{num(r.evaluation_hors_ligne.fraudes_signalees)}</strong></div>
            <div><div className="label">Légitimes signalés à tort</div><strong className="text-xl">{num(r.evaluation_hors_ligne.legitimes_signales_a_tort)}</strong></div>
            <div><div className="label">Fraudes manquées</div><strong className="text-xl">{num(r.evaluation_hors_ligne.fraudes_manquees)}</strong></div>
            <div><div className="label">Précision</div><strong className="text-xl">{dec(r.evaluation_hors_ligne.precision)}</strong></div>
            <div><div className="label">Rappel</div><strong className="text-xl">{dec(r.evaluation_hors_ligne.rappel)}</strong></div>
          </div>
          <Link to="/analyste/modele" className="mt-3 inline-block text-sm text-brand-700 underline">Détail : courbe précision-rappel, matrice de confusion, familles</Link>
        </section>
      )}
      <section className="card">
        <h2 className="mb-2 font-semibold">Détail des paiements en direct</h2>
        <table className="w-full"><thead><tr><th className="th">Décision</th><th className="th">Statut</th><th className="th">Nombre</th><th className="th">Montant</th></tr></thead>
          <tbody>{r.paiements_en_direct.map((x, i) => <tr key={i}><td className="td">{x.decision}</td><td className="td">{STATUS_FR[x.status]}</td><td className="td">{x.n}</td><td className="td tabular-nums">{dzd(x.amt)}</td></tr>)}</tbody></table>
      </section>
    </div>
  );
}
export default function Dashboard() { return <RequireRole role="analyst"><DashboardInner /></RequireRole>; }
