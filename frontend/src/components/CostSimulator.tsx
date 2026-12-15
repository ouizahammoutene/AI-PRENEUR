import { useState } from "react";
import type { SystemMetrics } from "../api/types";
import { num, SYSTEM_FR } from "../lib/format";

/** Simulateur de coût ILLUSTRATIF : hypothèses saisies par l'utilisateur × comptes MESURÉS sur le test
 *  synthétique (TP, FP, FN). Ce n'est jamais un gain ni une économie réels. */
const FIELDS = [
  { key: "manquee", label: "Coût d'une fraude manquée (DZD)", help: "montant perdu + traitement, par paiement frauduleux autorisé" },
  { key: "examen", label: "Coût d'examen d'une alerte (DZD)", help: "temps analyste, par alerte (vraie ou fausse)" },
  { key: "blocage", label: "Coût d'un blocage à tort (DZD)", help: "client honnête bloqué : friction, appel, risque de départ" },
] as const;
type Key = (typeof FIELDS)[number]["key"];
const EXEMPLE: Record<Key, string> = { manquee: "20000", examen: "500", blocage: "2000" };

function parse(v: string): number | null {
  if (!/^\d{1,9}$/.test(v.trim())) return null;
  return Number(v.trim());
}

export default function CostSimulator({ systems, order }: { systems: Record<string, SystemMetrics>; order: string[] }) {
  const [v, setV] = useState<Record<Key, string>>({ manquee: "", examen: "", blocage: "" });
  const c = { manquee: parse(v.manquee), examen: parse(v.examen), blocage: parse(v.blocage) };
  const ready = c.manquee !== null && c.examen !== null && c.blocage !== null;
  const rows = order.filter((k) => systems[k]).map((k) => {
    const t = systems[k].test;
    const alertes = t.fraudes_signalees + t.legitimes_signales_a_tort;
    const blocTort = t.decisions_par_label?.BLOCK?.legitime ?? 0;
    const total = ready ? t.fraudes_manquees * c.manquee! + alertes * c.examen! + blocTort * c.blocage! : null;
    return { k, fn: t.fraudes_manquees, tp: t.fraudes_signalees, fp: t.legitimes_signales_a_tort, alertes, blocTort, total };
  });
  return (
    <div className="card" data-testid="cost-simulator">
      <div className="mb-1 flex flex-wrap items-baseline gap-2">
        <h2 className="font-semibold">Simulateur de coût</h2>
        <span className="rounded bg-amber-200 px-2 py-0.5 text-xs font-semibold text-amber-900">illustratif, données synthétiques</span>
      </div>
      <p className="mb-3 text-sm text-slate-600">
        Vos hypothèses de coût, appliquées aux comptes <strong>mesurés</strong> sur le jeu de test synthétique (10 jours, 18 625 paiements).
        Le résultat montre comment le compromis fraudes manquées / fausses alertes se traduit selon <em>vos</em> hypothèses.
        <strong> Ce n'est ni un gain ni une économie réels</strong> : aucune donnée bancaire réelle, aucun coût réel n'est utilisé.
      </p>
      <div className="grid gap-3 sm:grid-cols-3">
        {FIELDS.map((f) => (
          <label key={f.key} className="text-sm">
            <span className="font-medium">{f.label}</span>
            <input className="input mt-1" inputMode="numeric" placeholder="à saisir" value={v[f.key]} data-testid={`cost-${f.key}`}
              onChange={(e) => setV({ ...v, [f.key]: e.target.value })} />
            <span className="text-xs text-slate-500">{f.help}</span>
          </label>
        ))}
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-slate-500">
        <button type="button" className="btn-ghost" onClick={() => setV(EXEMPLE)} data-testid="cost-example">Remplir avec un exemple</button>
        <span>Valeurs d'exemple <strong>arbitraires</strong>, non sourcées : à remplacer par les vôtres.</span>
      </div>
      <p className="mt-3 text-xs text-slate-500">Formule : coût = fraudes manquées × coût d'une fraude manquée + alertes × coût d'examen + blocages à tort × coût d'un blocage à tort.</p>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full" data-testid="cost-table"><thead><tr>
          <th className="th">Système</th><th className="th">Fraudes manquées</th><th className="th">Alertes (vraies + fausses)</th>
          <th className="th">Blocages à tort</th><th className="th">Coût illustratif (DZD)</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.k}><td className="td">{SYSTEM_FR[r.k] ?? r.k}</td><td className="td tabular-nums">{num(r.fn)}</td>
              <td className="td tabular-nums">{num(r.alertes)} ({num(r.tp)} + {num(r.fp)})</td><td className="td tabular-nums">{num(r.blocTort)}</td>
              <td className="td tabular-nums font-semibold">{r.total === null ? "—" : num(r.total)}</td></tr>))}</tbody></table>
      </div>
      {!ready && <p className="mt-2 text-xs text-slate-500">Saisissez les trois coûts (nombres entiers en DZD) pour voir le calcul.</p>}
    </div>
  );
}
