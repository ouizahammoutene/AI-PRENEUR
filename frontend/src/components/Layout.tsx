import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { session } from "../api/client";
import SyntheticBanner from "./SyntheticBanner";

type Link = [string, string];
type Group = { id?: string; num?: string; title?: string; question?: string; links: Link[] };
// Trois espaces aux responsabilités distinctes ; le Lab reste séparé de la file d'alertes.
const NAV: Record<string, Group[]> = {
  merchant: [{ links: [["/commercant", "Encaisser"]] }],
  payer: [{ links: [["/client", "Mon portefeuille"]] }],
  analyst: [
    { id: "Security Operations Center", num: "01", title: "Security Operations Center", question: "Que se passe-t-il ?",
      links: [["/analyste", "Vue d'ensemble"], ["/analyste/risques", "Risk Analytics"], ["/analyste/modele", "Model Performance"], ["/analyste/politiques", "Decision Policies"]] },
    { id: "Investigation Center", num: "02", title: "Investigation Center", question: "Que doit faire l'analyste ?",
      links: [["/analyste/file", "File d'alertes"], ["/analyste/transactions", "Transactions"], ["/analyste/graphe", "Relations"], ["/analyste/audit", "Journal d'audit"]] },
    { id: "Fraud Intelligence Lab", num: "03", title: "Fraud Intelligence Lab", question: "Notre moteur est-il fiable ?",
      links: [["/analyste/lab", "Scénarios et robustesse"]] },
    { links: [["/donnees", "Données utilisées"]] },
  ],
};
const ROLE_FR = { payer: "Client", merchant: "Commerçant", analyst: "Analyste" };

function Brand() {
  return (
    <NavLink to="/" className="flex items-center gap-2 tracking-tight" data-testid="brand">
      <span className="grid h-8 w-8 place-items-center rounded-md border border-brand-200 bg-brand-50 font-mono text-xs font-bold text-brand-700">QR</span>
      <span className="leading-tight"><span className="block font-semibold text-slate-900">QR Sentinel</span>
        <span className="block text-[10px] font-medium tracking-wide text-slate-500 uppercase">Premier module de Bank Sentinel</span></span>
    </NavLink>
  );
}

function linkCls(isActive: boolean) {
  return `block rounded-md px-3 py-1.5 text-sm ${isActive ? "bg-brand-50 font-semibold text-brand-700" : "text-slate-600 hover:bg-surface-2 hover:text-slate-900"}`;
}

export default function Layout() {
  const [s, setS] = useState(session.get());
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  useEffect(() => {
    const on = () => setS(session.get());
    window.addEventListener("qrs-session", on);
    return () => window.removeEventListener("qrs-session", on);
  }, []);
  useEffect(() => setOpen(false), [loc.pathname]);
  const nav = useNavigate();
  const groups = s ? NAV[s.role] : [];
  const sidebar = s?.role === "analyst";
  const who = s ? (
    <div className="flex items-center gap-3 text-sm">
      <span className="text-slate-600" data-testid="whoami">{ROLE_FR[s.role]} · <strong className="text-slate-900">{s.display_name}</strong></span>
      <button className="rounded-md border border-slate-300 px-3 py-1 text-xs text-slate-700 hover:bg-surface-2"
        onClick={() => { session.clear(); nav("/"); }}>Changer de compte</button>
    </div>) : <span className="text-sm text-slate-500">Non connecté</span>;

  return (
    <div className="min-h-screen bg-night">
      <SyntheticBanner />
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-night/95 backdrop-blur">
        <div className="flex items-center gap-4 px-4 py-2.5">
          {sidebar && (
            <button className="rounded-md border border-slate-300 px-2 py-1 text-slate-700 lg:hidden" aria-label="Menu" aria-expanded={open}
              onClick={() => setOpen(!open)} data-testid="menu-toggle">☰</button>)}
          <Brand />
          {!sidebar && groups.length > 0 && (
            <nav className="flex gap-1">{groups.flatMap((g) => g.links).map(([to, label]) => (
              <NavLink key={to} to={to} end className={({ isActive }) => linkCls(isActive)}>{label}</NavLink>))}</nav>)}
          <div className="ml-auto hidden sm:block">{who}</div>
        </div>
      </header>
      <div className="flex">
        {sidebar && (
          <aside className={`${open ? "block" : "hidden"} fixed inset-y-0 left-0 z-30 w-64 overflow-y-auto border-r border-slate-200 bg-night pt-4 lg:sticky lg:top-[57px] lg:block lg:h-[calc(100vh-57px)]`}
            data-testid="sidebar">
            <nav className="space-y-5 px-3 pb-6">
              {groups.map((g, i) => (
                <div key={i} data-testid={g.id ? `nav-${g.id}` : undefined}>
                  {g.title && (
                    <div className="mb-1 px-3">
                      <div className="text-[10px] font-semibold tracking-wider text-brand-700 uppercase"><span className="font-mono">{g.num}</span> · {g.title}</div>
                      <div className="text-[11px] text-slate-500">{g.question}</div>
                    </div>)}
                  {g.links.map(([to, label]) => <NavLink key={to} to={to} end className={({ isActive }) => linkCls(isActive)}>{label}</NavLink>)}
                </div>))}
              <div className="border-t border-slate-200 px-3 pt-3 sm:hidden">{who}</div>
            </nav>
          </aside>)}
        {sidebar && open && <div className="fixed inset-0 z-20 bg-black/50 lg:hidden" onClick={() => setOpen(false)} />}
        <main className="min-w-0 flex-1 px-4 py-6 lg:px-8">
          <div className="mx-auto max-w-7xl">
            {!sidebar && s && <div className="mb-4 sm:hidden">{who}</div>}
            <Outlet />
          </div>
          <footer className="mx-auto mt-10 max-w-7xl text-xs text-slate-400">
            Hackathon AI-PRENEUR — challenge C1. Connexion de démonstration (choix d'un compte), pas une vraie authentification.
          </footer>
        </main>
      </div>
    </div>
  );
}
