import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { PriorityAlert, SocOverview } from "../api/types";
import DecisionBadge from "../components/DecisionBadge";
import { PageTitle } from "../components/MetricCards";
import SocFeed from "../components/SocFeed";
import { DataTable, EmptyState, ErrorState, Loaded, SectionTitle, Skeleton, StatTile } from "../components/ui";
import { usePolling } from "../hooks/usePolling";
import { dt, dzd, num, VERDICT_FR } from "../lib/format";
import { RequireRole } from "./guard";

const PERIODES: [string, string][] = [["1h", "1 h"], ["24h", "24 h"], ["7j", "7 j"], ["tout", "Tout"]];

function Select({ value, onChange, options, label, testid }: { value: string; onChange: (v: string) => void; options: [string, string][]; label: string; testid: string }) {
  return (
    <label className="flex items-center gap-1 text-xs text-slate-500">{label}
      <select className="rounded-md border border-slate-300 px-2 py-1 text-xs" value={value} onChange={(e) => onChange(e.target.value)} data-testid={testid}>
        {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
    </label>
  );
}

function PriorityAlerts({ periode }: { periode: string }) {
  const [statut, setStatut] = useState("OPEN");
  const [niveau, setNiveau] = useState("");
  const [rows, setRows] = useState<PriorityAlert[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const load = useCallback(() => api<PriorityAlert[]>(`/api/soc/alerts?statut=${statut}&periode=${periode}${niveau ? `&niveau=${niveau}` : ""}`)
    .then((r) => { setRows(r); setErr(null); }).catch((e) => setErr(e.message)), [statut, niveau, periode]);
  useEffect(() => { setRows(null); void load(); }, [load]);
  usePolling(load, 5000, true);
  return (
    <div className="card" data-testid="priority-alerts">
      <SectionTitle title="Alertes prioritaires" sub="Tri : sévérité (BLOCK puis REVIEW), puis score affiché, puis récence. Une alerte n'est jamais une fraude confirmée."
        right={<div className="flex flex-wrap gap-2">
          <Select label="Statut" value={statut} onChange={setStatut} testid="filter-statut" options={[["OPEN", "Ouvertes"], ["CLOSED", "Qualifiées"], ["tous", "Toutes"]]} />
          <Select label="Niveau" value={niveau} onChange={setNiveau} testid="filter-niveau" options={[["", "Tous"], ["BLOCK", "Bloqué"], ["REVIEW", "Examen"]]} />
        </div>} />
      <ErrorState error={err} onRetry={load} />
      {rows === null ? <Skeleton lines={4} /> : (
        <DataTable rows={rows} rowKey={(r) => r.alert_id} testid="priority-table"
          empty={<EmptyState title="Aucune alerte pour ces filtres">Les alertes apparaissent quand le moteur met un paiement en examen ou le bloque.</EmptyState>}
          cols={[
            { h: "Niveau", c: (r) => <DecisionBadge decision={r.decision} /> },
            { h: "Score affiché", title: "max(probabilité du modèle, plancher du garde-fou)", cls: "font-mono tabular-nums", c: (r) => r.score.toFixed(3) },
            { h: "Date", cls: "font-mono text-xs whitespace-nowrap", c: (r) => dt(r.created_at) },
            { h: "Paiement", c: (r) => <Link className="font-mono text-xs text-brand-700 hover:underline" to={`/analyste/paiements/${r.payment_id}`}>{r.payment_id}</Link> },
            { h: "Client → commerçant", cls: "font-mono text-xs whitespace-nowrap", c: (r) => `${r.payer_user_id} → ${r.merchant_id}` },
            { h: "Montant", cls: "font-mono text-xs tabular-nums whitespace-nowrap", c: (r) => dzd(r.amount_centimes) },
            { h: "Raison principale", cls: "text-xs text-slate-600", c: (r) => r.reasons[0]?.label ?? "—" },
            { h: "Verdict", cls: "text-xs", c: (r) => (r.verdict ? VERDICT_FR[r.verdict] : <span className="text-slate-500">à qualifier</span>) },
          ]} />)}
    </div>
  );
}

function SocInner() {
  const [periode, setPeriode] = useState("tout");
  const [o, setO] = useState<SocOverview | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const load = useCallback(() => api<SocOverview>(`/api/soc/overview?periode=${periode}`).then((r) => { setO(r); setErr(null); }).catch((e) => setErr(e.message)), [periode]);
  useEffect(() => { void load(); }, [load]);
  usePolling(load, 4000, true);
  return (
    <div className="space-y-6">
      <PageTitle title="Security Operations Center — vue d'ensemble"
        sub="Que se passe-t-il ? Indicateurs calculés depuis la base de démo. Live, historique synthétique et simulations sont toujours comptés séparément ; les métriques du modèle sont dans Model Performance." />
      <div className="flex flex-wrap items-center gap-2" data-testid="period-filter">
        <span className="text-xs text-slate-500">Période :</span>
        {PERIODES.map(([v, l]) => (
          <button key={v} onClick={() => setPeriode(v)} data-testid={`periode-${v}`}
            className={`rounded-md border px-2.5 py-1 text-xs ${periode === v ? "border-brand-600 bg-brand-50 text-brand-700" : "border-slate-300 text-slate-600 hover:bg-surface-2"}`}>{l}</button>))}
      </div>
      <Loaded data={o} error={err} onRetry={load} lines={4}>{(o) => (
        <>
          <section>
            <h2 className="mb-2 text-xs font-semibold tracking-wide text-slate-500 uppercase">Paiements live (démo) — décisions du moteur</h2>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              <StatTile scope="live" label="Volume" value={num(o.live.volume)} hint={dzd(o.live.montant_centimes)} testid="kpi-volume" />
              <StatTile scope="live" label="Autorisés" value={num(o.live.AUTHORIZE)} tone="authorize" hint={o.live.solde_insuffisant ? `dont ${o.live.solde_insuffisant} refusés pour solde insuffisant` : undefined} testid="kpi-authorize" />
              <StatTile scope="live" label="En examen" value={num(o.live.REVIEW)} tone="review" testid="kpi-review" />
              <StatTile scope="live" label="Bloqués" value={num(o.live.BLOCK)} tone="block" testid="kpi-block" />
              <StatTile scope="live" label="Alertes ouvertes" value={num(o.alertes_live.ouvertes)} hint={`${o.alertes_live.fermees} qualifiées`} testid="kpi-open" />
            </div>
          </section>
          <section>
            <h2 className="mb-2 text-xs font-semibold tracking-wide text-slate-500 uppercase">Alertes qualifiées par un analyste humain</h2>
            <div className="grid gap-3 sm:grid-cols-3">
              <StatTile scope="verdicts" label="Fraudes confirmées" value={num(o.verdicts.humain.fraudes_confirmees)} testid="bucket-confirmed" hint="Verdict « fraude confirmée »." />
              <StatTile scope="verdicts" label="Fausses alertes" value={num(o.verdicts.humain.fausses_alertes)} testid="bucket-false" hint="Verdict « légitime » : paiement signalé à tort." />
              <StatTile scope="verdicts" label="En attente" value={num(o.verdicts.humain.en_attente)} testid="bucket-pending" hint="Sans verdict ou transmises." />
            </div>
            {o.verdicts.simule.fraudes_confirmees + o.verdicts.simule.fausses_alertes > 0 && (
              <p className="note mt-2">Verdicts simulés (script de démo, non humains) : {o.verdicts.simule.fraudes_confirmees} « fraude » et {o.verdicts.simule.fausses_alertes} « légitime » — exclus des chiffres ci-dessus.</p>)}
          </section>
          <section className="grid gap-3 sm:grid-cols-2">
            <StatTile scope="historique" label="Historique synthétique initialisé" value={num(o.historique_synthetique.volume)} testid="kpi-historique"
              hint={<>{o.historique_synthetique.note} {o.historique_synthetique.debut ? `Du ${dt(o.historique_synthetique.debut)} au ${dt(o.historique_synthetique.fin)}.` : ""}</>} />
            <StatTile scope="simulation" label="Simulations de démo" value={num(o.simulations.nombre)} hint={o.simulations.note} testid="kpi-simulations" />
          </section>
        </>)}
      </Loaded>
      <div className="grid gap-6 2xl:grid-cols-5">
        <div className="min-w-0 2xl:col-span-3"><PriorityAlerts periode={periode} /></div>
        <div className="min-w-0 2xl:col-span-2"><SocFeed /></div>
      </div>
    </div>
  );
}
export default function Dashboard() { return <RequireRole role="analyst"><SocInner /></RequireRole>; }
