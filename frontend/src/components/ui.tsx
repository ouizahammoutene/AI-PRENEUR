import type { ReactNode } from "react";

/** Système de design partagé : tuiles, tableau, états vide / erreur / chargement. */

export function StatTile({ label, value, hint, tone = "plain", testid, scope }: {
  label: string; value: ReactNode; hint?: ReactNode; testid?: string;
  tone?: "plain" | "authorize" | "review" | "block" | "accent";
  scope?: "live" | "historique" | "simulation" | "verdicts";
}) {
  const tones = { plain: "text-slate-900", authorize: "text-emerald-700", review: "text-amber-700", block: "text-red-700", accent: "text-brand-700" };
  const scopes = { live: "Live (démo)", historique: "Historique synthétique", simulation: "Simulation", verdicts: "Verdicts humains" };
  return (
    <div className="rounded-xl border border-slate-200 bg-surface px-4 py-3" data-testid={testid}>
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-semibold tracking-wide text-slate-500 uppercase">{label}</span>
        {scope && <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[9px] font-semibold tracking-wide text-slate-500 uppercase">{scopes[scope]}</span>}
      </div>
      <div className={`mt-1 font-mono text-3xl font-semibold tabular-nums ${tones[tone]}`}>{value}</div>
      {hint && <div className="mt-1 text-xs text-slate-500">{hint}</div>}
    </div>
  );
}

export function EmptyState({ title, children, testid }: { title: string; children?: ReactNode; testid?: string }) {
  return (
    <div className="rounded-lg border border-dashed border-slate-300 px-4 py-6 text-center" data-testid={testid ?? "empty-state"}>
      <div className="text-sm font-semibold text-slate-700">{title}</div>
      {children && <div className="mt-1 text-xs text-slate-500">{children}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: string | null; onRetry?: () => void }) {
  if (!error) return null;
  return (
    <div role="alert" className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800" data-testid="error-state">
      <span>{error}</span>
      {onRetry && <button className="btn-ghost px-2 py-1 text-xs" onClick={onRetry}>Réessayer</button>}
    </div>
  );
}

export function Skeleton({ lines = 3, testid }: { lines?: number; testid?: string }) {
  return (
    <div className="animate-pulse space-y-2" aria-busy="true" aria-label="Chargement" data-testid={testid ?? "skeleton"}>
      {Array.from({ length: lines }, (_, i) => <div key={i} className="h-4 rounded bg-slate-100" style={{ width: `${90 - i * 12}%` }} />)}
    </div>
  );
}

/** Garde de chargement : erreur > chargement > contenu. */
export function Loaded<T>({ data, error, onRetry, children, lines }: {
  data: T | null | undefined; error: string | null; onRetry?: () => void; children: (d: T) => ReactNode; lines?: number;
}) {
  if (error) return <ErrorState error={error} onRetry={onRetry} />;
  if (data === null || data === undefined) return <Skeleton lines={lines} />;
  return <>{children(data)}</>;
}

export function DataTable<T>({ rows, cols, empty, rowKey, testid, rowClass }: {
  rows: T[]; cols: { h: ReactNode; c: (r: T) => ReactNode; cls?: string; title?: string }[];
  empty: ReactNode; rowKey: (r: T) => string | number; testid?: string; rowClass?: (r: T) => string;
}) {
  if (!rows.length) return <>{empty}</>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full" data-testid={testid}>
        <thead><tr>{cols.map((c, i) => <th key={i} className="th" title={c.title}>{c.h}</th>)}</tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={rowKey(r)} className={`hover:bg-surface-2 ${rowClass?.(r) ?? ""}`}>
            {cols.map((c, i) => <td key={i} className={`td ${c.cls ?? ""}`}>{c.c(r)}</td>)}
          </tr>))}</tbody>
      </table>
    </div>
  );
}

export function SectionTitle({ title, sub, right }: { title: string; sub?: ReactNode; right?: ReactNode }) {
  return (
    <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
      <div><h2 className="font-semibold text-slate-900">{title}</h2>{sub && <p className="text-xs text-slate-500">{sub}</p>}</div>
      {right}
    </div>
  );
}
