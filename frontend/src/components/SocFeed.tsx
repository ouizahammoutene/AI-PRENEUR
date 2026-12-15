import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { Feed, FeedItem } from "../api/types";
import { usePolling } from "../hooks/usePolling";
import { dt, dzd } from "../lib/format";
import DecisionBadge from "./DecisionBadge";
import { EmptyState, ErrorState, SectionTitle, Skeleton } from "./ui";

const KIND: Record<FeedItem["kind"], [string, string]> = {
  live: ["live", "border-brand-200 bg-brand-50 text-brand-700"],
  historique: ["historique", "border-slate-300 bg-slate-100 text-slate-500"],
  simulation: ["simulation", "border-slate-400 bg-surface-2 text-slate-800"],
};

/** Flux SOC : interrogation périodique (3 s) avec curseur `since` ; ce n'est pas du streaming. */
export default function SocFeed({ intervalMs = 3000 }: { intervalMs?: number }) {
  const [items, setItems] = useState<FeedItem[] | null>(null);
  const [mode, setMode] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [last, setLast] = useState<string | null>(null);
  const cursor = useRef<string | null>(null);
  const first = useRef(true);
  const load = useCallback(async () => {
    try {
      const q = cursor.current ? `?since=${encodeURIComponent(cursor.current)}` : "";
      const f = await api<Feed>(`/api/soc/feed${q}`);
      setMode(f.mode);
      cursor.current = f.cursor;
      setItems((prev) => {
        const merged = first.current ? f.items : [...f.items, ...(prev ?? [])];
        first.current = false;
        const seen = new Set<string>();
        return merged.filter((x) => (seen.has(x.kind + x.id) ? false : (seen.add(x.kind + x.id), true))).slice(0, 60);
      });
      setErr(null);
      setLast(new Date().toLocaleTimeString("fr-FR"));
    } catch (e) { setErr((e as Error).message); }
  }, []);
  useEffect(() => { void load(); }, [load]);
  usePolling(load, intervalMs, true);
  return (
    <div className="card" data-testid="soc-feed">
      <SectionTitle title="Flux de transactions" sub={<>{mode || "Actualisation périodique, pas du streaming."} Dernière actualisation : {last ?? "—"}.</>} />
      <ErrorState error={err} onRetry={load} />
      {items === null ? <Skeleton lines={5} /> : items.length === 0 ? <EmptyState title="Aucune transaction">Aucun paiement live ni historique.</EmptyState> : (
        <ul className="max-h-[520px] divide-y divide-slate-100 overflow-y-auto">
          {items.map((x) => (
            <li key={x.kind + x.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm" data-testid={`feed-${x.kind}`}>
              <span className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase ${KIND[x.kind][1]}`}>{KIND[x.kind][0]}</span>
              <span className="font-mono text-xs text-slate-500">{dt(x.created_at)}</span>
              {x.kind === "live" ? <Link className="font-mono text-xs text-brand-700 hover:underline" to={`/analyste/paiements/${x.id}`}>{x.id}</Link>
                : x.kind === "historique" ? <Link className="font-mono text-xs text-slate-500 hover:underline" to={`/analyste/paiements/${x.id}`}>{x.id}</Link>
                : <span className="font-mono text-xs text-slate-500" title="Simulation de démo : aucun paiement enregistré">{x.id}</span>}
              <span className="text-xs text-slate-600">{x.payer_user_id} → {x.merchant_name ?? x.merchant_id}</span>
              <span className="ml-auto font-mono text-xs tabular-nums">{dzd(x.amount_centimes)}</span>
              {x.kind === "historique" ? <span className="w-16 text-right text-[11px] text-slate-500">non scoré</span> : <span className="w-16 text-right"><DecisionBadge decision={x.decision} /></span>}
            </li>))}
        </ul>)}
      <p className="mt-2 text-[11px] text-slate-500">« historique » = historique synthétique initialisé (non scoré). « simulation » = simulation de démo, comptée dans aucun indicateur live.</p>
    </div>
  );
}
