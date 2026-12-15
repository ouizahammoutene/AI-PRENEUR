import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import type { EntityHit, Graph, GraphNode } from "../api/types";
import { PageTitle } from "../components/MetricCards";
import RelationGraph from "../components/RelationGraph";
import { EmptyState, Loaded } from "../components/ui";
import { RequireRole } from "./guard";

const TYPES: [string, string][] = [["payer", "Client"], ["merchant", "Commerçant"], ["device", "Appareil"], ["account", "Compte"], ["payment", "Paiement"]];

function Inner() {
  const [sp, setSp] = useSearchParams();
  const type = sp.get("type") ?? "", id = sp.get("id") ?? "";
  // client / commerçant : les 8 voisins les plus fréquents d'abord, puis « Voir plus » (25 au plus)
  const step = type === "payer" || type === "merchant" ? 8 : 25;
  const [limit, setLimit] = useState(step);
  useEffect(() => setLimit(step), [type, id, step]);
  const [g, setG] = useState<Graph | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<EntityHit[]>([]);
  const load = useCallback(() => {
    if (!type || !id) return;
    setG(null); setErr(null);
    api<Graph>(`/api/analyst/graph?type=${type}&id=${encodeURIComponent(id)}&limit=${limit}`).then(setG).catch((e) => setErr(e.message));
  }, [type, id, limit]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (q.trim().length < 2) { setHits([]); return; }
    const t = window.setTimeout(() => api<EntityHit[]>(`/api/analyst/entities?q=${encodeURIComponent(q.trim())}`).then(setHits).catch(() => setHits([])), 250);
    return () => window.clearTimeout(t);
  }, [q]);
  const go = (t: string, r: string) => { setSp({ type: t, id: r }); setQ(""); setHits([]); };
  return (
    <div className="space-y-5">
      <PageTitle title="Relations entre entités" sub="Réseau centré sur une entité (25 voisins au plus). Chaque lien vient d'une jointure SQL vérifiable, affichée au survol." />
      <p className="note" data-testid="graph-warning"><strong>Un lien n'est pas une preuve de fraude ; il oriente l'enquête.</strong> Limites des données : aucun appareil n'est partagé entre payeurs dans le jeu d'origine ; en démo live, le bénéficiaire est toujours le compte du commerçant.</p>
      <div className="card">
        <label className="label" htmlFor="entity-search">Rechercher une entité</label>
        <input id="entity-search" className="input" placeholder="P00404, M00248, ACC_M00248, D000479, identifiant de paiement…" value={q} onChange={(e) => setQ(e.target.value)} data-testid="entity-search" />
        {hits.length > 0 && (
          <ul className="mt-2 max-h-60 divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200" data-testid="entity-hits">
            {hits.map((h) => (
              <li key={h.type + h.ref}><button className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-sm hover:bg-surface-2" onClick={() => go(h.type, h.ref)}>
                <span className="w-24 text-[10px] font-semibold text-slate-500 uppercase">{TYPES.find((t) => t[0] === h.type)?.[1] ?? h.type}</span>{h.label}</button></li>))}
          </ul>)}
      </div>
      {!type || !id ? <EmptyState title="Choisissez une entité">Recherchez un client, un commerçant, un appareil, un compte ou un paiement, ou ouvrez ce réseau depuis le détail d'une alerte.</EmptyState> : (
        <div className="card">
          <Loaded data={g} error={err} onRetry={load} lines={6}>{(g) => (
            <div className="grid gap-5 xl:grid-cols-4">
              <div className="xl:col-span-3"><RelationGraph g={g} onSelect={(n: GraphNode) => (n.center ? undefined : go(n.type, n.ref))} /></div>
              <aside className="space-y-3 text-sm">
                <div><div className="label">Entité au centre</div><div className="font-mono">{g.center}</div>
                  {type === "payment" && <Link className="text-xs text-brand-700 underline" to={`/analyste/paiements/${id}`}>Ouvrir le détail du paiement</Link>}</div>
                <div><div className="label">Voisins affichés</div><div className="font-mono" data-testid="graph-count">{g.voisins_affiches} / {g.voisins_total}</div>
                  {g.tronque && <div className="text-xs text-slate-500">Les plus fréquents d'abord ; épaisseur d'un lien ∝ nombre de paiements.</div>}
                  {g.tronque && limit < 25 && <button className="btn-ghost mt-2 py-1 text-xs" onClick={() => setLimit(Math.min(25, limit + 8))} data-testid="graph-more">Voir plus</button>}</div>
                {g.notes.length > 0 && <div><div className="label">Constats</div>
                  <ul className="space-y-1 text-xs text-slate-600" data-testid="graph-notes">{g.notes.map((n, i) => <li key={i}>{n}</li>)}</ul></div>}
                <div><div className="label">Liens ({g.edges.length})</div>
                  <ul className="max-h-64 space-y-1 overflow-y-scroll rounded-lg border border-slate-200 p-2 pr-3 text-xs [scrollbar-color:#34445f_transparent] [scrollbar-width:thin]" data-testid="graph-links">{g.edges.map((e, i) => (
                    <li key={i} className="font-mono text-[11px] text-slate-600" title={`source SQL : ${e.sql}`}>{e.source.split(":")[1]} → {e.target.split(":")[1]} : {e.label}</li>))}</ul></div>
              </aside>
            </div>)}
          </Loaded>
        </div>)}
    </div>
  );
}
export default function Relations() { return <RequireRole role="analyst"><Inner /></RequireRole>; }
