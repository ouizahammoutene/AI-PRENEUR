import type { ReactNode } from "react";

export function Stat({ label, value, hint, tone = "slate", testid }: { label: string; value: ReactNode; hint?: ReactNode; tone?: "slate" | "red" | "emerald" | "amber" | "brand"; testid?: string }) {
  const tones = { slate: "text-slate-900", red: "text-red-700", emerald: "text-emerald-700", amber: "text-amber-700", brand: "text-brand-700" };
  return (
    <div className="card" data-testid={testid}>
      <div className="label">{label}</div>
      <div className={`text-3xl font-bold tabular-nums ${tones[tone]}`}>{value}</div>
      {hint && <div className="mt-1 text-xs text-slate-500">{hint}</div>}
    </div>
  );
}

export function PageTitle({ title, sub }: { title: string; sub?: ReactNode }) {
  return (
    <div className="mb-5">
      <h1 className="text-2xl font-bold text-slate-900">{title}</h1>
      {sub && <p className="mt-1 text-sm text-slate-600">{sub}</p>}
    </div>
  );
}

export function ErrorBox({ error }: { error: string | null }) {
  if (!error) return null;
  return <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{error}</div>;
}
