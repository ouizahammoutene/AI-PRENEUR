import { useMemo, useState } from "react";
import type { Graph, GraphEdge, GraphNode } from "../api/types";

/** Graphe ego radial dessiné à la main (SVG, aucune dépendance). Chaque arête vient d'une jointure SQL
 *  (affichée au survol). Une relation n'est jamais une preuve de fraude. */
const TYPE: Record<string, { letter: string; label: string }> = {
  payer: { letter: "C", label: "Client (payeur)" }, merchant: { letter: "M", label: "Commerçant" },
  device: { letter: "A", label: "Appareil" }, account: { letter: "B", label: "Compte bénéficiaire" },
  payment: { letter: "T", label: "Transaction / alerte" },
};
const DEC: Record<string, string> = { AUTHORIZE: "#34d399", REVIEW: "#fbbf24", BLOCK: "#f87171" };
const W = 820, H = 640, CX = W / 2, CY = H / 2, R1 = 150, R2 = 250;

type Pos = { x: number; y: number };

function layout(g: Graph): Record<string, Pos> {
  // Secteurs angulaires proportionnels à (1 + nombre d'enfants) : les voisins de 2e niveau s'étalent sans se chevaucher.
  const pos: Record<string, Pos> = { [g.center]: { x: CX, y: CY } };
  const adj = (id: string) => g.edges.filter((e) => e.source === id || e.target === id).map((e) => (e.source === id ? e.target : e.source));
  const ring1 = [...new Set(adj(g.center))].filter((id) => id !== g.center);
  const kids: Record<string, string[]> = Object.fromEntries(ring1.map((id) => [id, []]));
  const orphans: string[] = [];
  g.nodes.map((n) => n.id).filter((id) => id !== g.center && !ring1.includes(id)).forEach((id) => {
    const parent = adj(id).find((x) => ring1.includes(x));
    if (parent) kids[parent].push(id); else orphans.push(id);
  });
  const weight = (id: string) => 1 + kids[id].length;
  const total = ring1.reduce((a, id) => a + weight(id), 0) + orphans.length || 1;
  let acc = -Math.PI / 2;
  // sans 2e niveau, l'anneau s'agrandit pour laisser ~56 px entre voisins
  const r1 = ring1.length && total === ring1.length ? Math.max(R1, Math.min(R2 + 20, (ring1.length * 56) / (2 * Math.PI))) : R1;
  ring1.forEach((id) => {
    const span = (2 * Math.PI * weight(id)) / total;
    const mid = acc + span / 2;
    pos[id] = { x: CX + r1 * Math.cos(mid), y: CY + r1 * Math.sin(mid) };
    const spread = Math.min(span, Math.PI);           // enfants dans un demi-cercle au plus autour du parent
    kids[id].forEach((k, j) => {
      const a = mid - spread / 2 + (spread * (j + 0.5)) / kids[id].length;
      const r = R2 + (j % 2) * 28;
      pos[k] = { x: CX + r * Math.cos(a), y: CY + r * Math.sin(a) };
    });
    acc += span;
  });
  orphans.forEach((id, j) => {
    const a = acc + ((2 * Math.PI * (j + 0.5)) / total);
    pos[id] = { x: CX + R2 * Math.cos(a), y: CY + R2 * Math.sin(a) };
  });
  return pos;
}

export default function RelationGraph({ g, onSelect }: { g: Graph; onSelect: (n: GraphNode) => void }) {
  const pos = useMemo(() => layout(g), [g]);
  const maxCount = Math.max(1, ...g.edges.map((e) => e.count));
  const [hover, setHover] = useState<{ x: number; y: number; title: string; body: string } | null>(null);
  const edgeTip = (e: GraphEdge) => ({ title: e.label, body: `Type : ${e.type} · source SQL : ${e.sql}` });
  return (
    <div className="relative" data-testid="relation-graph">
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Graphe de relations">
        <circle cx={CX} cy={CY} r={R1} fill="none" stroke="#1b2640" strokeDasharray="3 6" />
        <circle cx={CX} cy={CY} r={R2} fill="none" stroke="#1b2640" strokeDasharray="3 6" />
        {g.edges.map((e, i) => {
          const a = pos[e.source], b = pos[e.target];
          if (!a || !b) return null;
          const mismatch = e.type === "qr_other_account" || e.label.includes("≠");
          return (
            <g key={i} data-testid="graph-edge" onMouseMove={(ev) => setHover({ x: ev.nativeEvent.offsetX, y: ev.nativeEvent.offsetY, ...edgeTip(e) })} onMouseLeave={() => setHover(null)}>
              <line x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke="transparent" strokeWidth={12} />
              <line x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke={mismatch ? "#22d3ee" : "#34445f"} strokeDasharray={e.type === "shares_entity" ? "4 4" : undefined}
                strokeWidth={1 + (5 * e.count) / maxCount} />
            </g>);
        })}
        {g.nodes.map((n) => {
          const p = pos[n.id];
          if (!p) return null;
          const t = TYPE[n.type] ?? { letter: "?", label: n.type };
          const r = n.center ? 26 : 18;
          const ring = n.decision ? DEC[n.decision] : n.center ? "#22d3ee" : "#66768f";
          return (
            <g key={n.id} transform={`translate(${p.x},${p.y})`} className="cursor-pointer" data-testid={`graph-node-${n.type}`}
              onClick={() => onSelect(n)}
              onMouseMove={(ev) => setHover({ x: ev.nativeEvent.offsetX, y: ev.nativeEvent.offsetY, title: `${t.label} · ${n.ref}`,
                body: [n.label !== n.ref ? n.label : "", n.alertes !== undefined ? `${n.alertes} alerte(s) live liée(s)` : "", n.center ? "Entité au centre" : "Cliquer pour recentrer"].filter(Boolean).join(" · ") })}
              onMouseLeave={() => setHover(null)}>
              <circle r={r} fill={n.center ? "#0b2733" : "#0f1729"} stroke={ring} strokeWidth={n.center ? 2.5 : 1.5} />
              <text textAnchor="middle" dy="0.35em" fontSize={n.center ? 15 : 12} fontWeight={700} fill="#edf1f7" fontFamily="ui-monospace, monospace">{t.letter}</text>
              <text textAnchor="middle" y={r + 13} fontSize={10} fill="#a5b2c6" fontFamily="ui-monospace, monospace">
                <title>{`${t.label} · ${n.ref}${n.label !== n.ref ? " · " + n.label : ""}`}</title>{n.ref.length > 12 ? n.ref.slice(0, 11) + "…" : n.ref}</text>
            </g>);
        })}
      </svg>
      {hover && (
        <div className="pointer-events-none absolute z-10 max-w-xs rounded-lg border border-slate-300 bg-surface px-3 py-2 text-xs shadow-lg"
          style={{ left: 8, top: 8 }} data-testid="graph-tooltip">
          <div className="font-semibold text-slate-900">{hover.title}</div>
          <div className="mt-0.5 font-mono text-[11px] text-slate-600">{hover.body}</div>
        </div>)}
      <div className="mt-2 flex flex-wrap gap-3 text-[11px] text-slate-500">
        {Object.values(TYPE).map((t) => <span key={t.letter}><span className="font-mono font-bold text-slate-800">{t.letter}</span> {t.label}</span>)}
        <span>— trait cyan : bénéficiaire différent du compte du commerçant · pointillés : autre alerte partageant une entité</span>
      </div>
    </div>
  );
}
