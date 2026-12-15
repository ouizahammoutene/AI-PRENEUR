import { useCallback, useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api/client";
import type { SocAnalytics } from "../api/types";
import { PageTitle } from "../components/MetricCards";
import { DataTable, EmptyState, Loaded } from "../components/ui";
import { CH } from "../lib/chart";
import { num, RULE_FR } from "../lib/format";
import { RequireRole } from "./guard";

function Panel({ question, note, scope, children, testid }: { question: string; note?: string; scope: string; children: React.ReactNode; testid: string }) {
  return (
    <div className="card" data-testid={testid}>
      <div className="mb-1 flex items-start justify-between gap-2">
        <h2 className="font-semibold">{question}</h2>
        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[9px] font-semibold whitespace-nowrap text-slate-500 uppercase">{scope}</span>
      </div>
      {note && <p className="mb-2 text-xs text-slate-500">{note}</p>}
      {children}
    </div>
  );
}

const ruleLabel = (c: string) => {
  const [kind, ...rest] = c.split("_");
  const code = rest.join("_");
  return `${RULE_FR[code] ?? code}${kind === "SIGNAL" ? " (signal)" : ""}`;
};

function Inner() {
  const [a, setA] = useState<SocAnalytics | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const load = useCallback(() => api<SocAnalytics>("/api/soc/analytics").then((r) => { setA(r); setErr(null); }).catch((e) => setErr(e.message)), []);
  useEffect(() => { void load(); }, [load]);
  return (
    <div className="space-y-6">
      <PageTitle title="Risk Analytics" sub="Répartitions et tendances. Chaque graphique répond à une question ; live et historique synthétique ne sont jamais fusionnés." />
      <Loaded data={a} error={err} onRetry={load} lines={6}>{(a) => (
        <div className="grid gap-6 lg:grid-cols-2">
          <Panel scope="Live" testid="ra-hourly" question={a.live_decisions_par_heure.question}>
            {a.live_decisions_par_heure.series.length === 0 ? <EmptyState title="Aucun paiement live">Effectuez des paiements de démo pour voir la tendance.</EmptyState> : (
              <div className="h-64"><ResponsiveContainer><BarChart data={a.live_decisions_par_heure.series.map((s) => ({ ...s, h: s.heure.slice(11, 13) + " h" }))}>
                <CartesianGrid stroke={CH.grid} vertical={false} /><XAxis dataKey="h" tick={CH.axis} /><YAxis allowDecimals={false} tick={CH.axis} />
                <Tooltip {...CH.tooltip} /><Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="AUTHORIZE" name="Autorisés" stackId="d" fill={CH.authorize} isAnimationActive={false} />
                <Bar dataKey="REVIEW" name="Examen" stackId="d" fill={CH.review} isAnimationActive={false} />
                <Bar dataKey="BLOCK" name="Bloqués" stackId="d" fill={CH.block} isAnimationActive={false} />
              </BarChart></ResponsiveContainer></div>)}
          </Panel>
          <Panel scope="Live" testid="ra-rules" question={a.live_regles_sur_alertes.question}
            note={`${a.live_regles_sur_alertes.alertes} alertes live. Une règle présente n'est pas forcément la cause de l'alerte (voir le reçu de décision).`}>
            {a.live_regles_sur_alertes.series.length === 0 ? <EmptyState title="Aucune règle sur les alertes live" /> : (
              <div className="h-64"><ResponsiveContainer><BarChart layout="vertical" data={a.live_regles_sur_alertes.series.map((s) => ({ ...s, label: ruleLabel(s.code) }))} margin={{ left: 40 }}>
                <CartesianGrid stroke={CH.grid} horizontal={false} /><XAxis type="number" allowDecimals={false} tick={CH.axis} />
                <YAxis type="category" dataKey="label" width={190} tick={CH.axis} /><Tooltip {...CH.tooltip} />
                <Bar dataKey="alertes" name="Alertes" fill={CH.accent} isAnimationActive={false} />
              </BarChart></ResponsiveContainer></div>)}
          </Panel>
          <Panel scope="Live" testid="ra-categories" question={a.live_par_categorie.question}>
            <DataTable rows={a.live_par_categorie.series} rowKey={(r) => r.categorie}
              empty={<EmptyState title="Aucun paiement live" />}
              cols={[{ h: "Catégorie", c: (r) => r.categorie }, { h: "Paiements", cls: "font-mono", c: (r) => num(r.paiements) },
                     { h: "Alertes", cls: "font-mono", c: (r) => num(r.alertes) }]} />
          </Panel>
          <Panel scope="Historique synthétique" testid="ra-amounts" question={a.historique_montants.question} note={a.historique_montants.note}>
            <div className="h-64"><ResponsiveContainer><BarChart data={a.historique_montants.series}>
              <CartesianGrid stroke={CH.grid} vertical={false} /><XAxis dataKey="tranche_dzd" tick={CH.axis} /><YAxis tick={CH.axis} />
              <Tooltip {...CH.tooltip} /><Bar dataKey="paiements" name="Paiements" fill={CH.series[1]} isAnimationActive={false} />
            </BarChart></ResponsiveContainer></div>
            <p className="text-[11px] text-slate-500">Tranches en DZD.</p>
          </Panel>
          <div className="lg:col-span-2">
            <Panel scope="Historique synthétique" testid="ra-daily" question={a.historique_par_jour.question} note={a.historique_par_jour.note}>
              <div className="h-56"><ResponsiveContainer><BarChart data={a.historique_par_jour.series}>
                <CartesianGrid stroke={CH.grid} vertical={false} /><XAxis dataKey="jour" tick={CH.axis} minTickGap={24} /><YAxis tick={CH.axis} />
                <Tooltip {...CH.tooltip} /><Bar dataKey="paiements" name="Paiements" fill={CH.series[2]} isAnimationActive={false} />
              </BarChart></ResponsiveContainer></div>
            </Panel>
          </div>
        </div>)}
      </Loaded>
    </div>
  );
}
export default function RiskAnalytics() { return <RequireRole role="analyst"><Inner /></RequireRole>; }
