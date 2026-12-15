import { useEffect, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { session } from "../api/client";
import SyntheticBanner from "./SyntheticBanner";

type Link = [string, string];
type Group = { title?: string; links: Link[] };
// Modules BANK SENTINEL : le Lab reste séparé de la file de revue (aucun mélange).
const NAV: Record<string, Group[]> = {
  merchant: [{ links: [["/commercant", "Encaisser"]] }],
  payer: [{ links: [["/client", "Mon portefeuille"]] }],
  analyst: [
    { title: "Investigation Center", links: [["/analyste", "Tableau de bord"], ["/analyste/file", "File de revue"], ["/analyste/transactions", "Transactions"], ["/analyste/audit", "Journal"]] },
    { title: "Detection Engine", links: [["/analyste/modele", "Modèle"]] },
    { title: "Fraud Intelligence Lab", links: [["/analyste/lab", "Lab"]] },
    { links: [["/donnees", "Données"]] },
  ],
};
const ROLE_FR = { payer: "Client", merchant: "Commerçant", analyst: "Analyste" };

export default function Layout() {
  const [s, setS] = useState(session.get());
  useEffect(() => {
    const on = () => setS(session.get());
    window.addEventListener("qrs-session", on);
    return () => window.removeEventListener("qrs-session", on);
  }, []);
  const nav = useNavigate();
  return (
    <div className="min-h-screen">
      <SyntheticBanner />
      <header className="border-b border-slate-200 bg-brand-900 text-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <NavLink to="/" className="flex items-center gap-2 tracking-tight" data-testid="brand">
            <span className="grid h-7 w-7 place-items-center rounded-md bg-white text-xs font-black text-brand-900">QR</span>
            <span className="leading-tight"><span className="block font-bold">QR Sentinel</span>
              <span className="block text-[10px] font-medium tracking-wide text-white/70 uppercase">premier module de BANK SENTINEL</span></span>
          </NavLink>
          <nav className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
            {(s ? NAV[s.role] : []).map((g, i) => (
              <div key={i} className={`flex items-center gap-1 ${g.title ? "rounded-lg bg-white/5 py-0.5 pl-2" : ""}`} data-testid={g.title ? `nav-${g.title}` : undefined}>
                {g.title && <span className="mr-1 text-[10px] font-semibold tracking-wide text-white/60 uppercase">{g.title}</span>}
                {g.links.map(([to, label]) => (
                  <NavLink key={to} to={to} end
                    className={({ isActive }) => `rounded-md px-3 py-1.5 ${isActive ? "bg-white/15 font-semibold" : "text-white/80 hover:bg-white/10"}`}>
                    {label}
                  </NavLink>
                ))}
              </div>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3 text-sm">
            {s ? (
              <>
                <span className="text-white/80" data-testid="whoami">{ROLE_FR[s.role]} · <strong className="text-white">{s.display_name}</strong></span>
                <button className="rounded-md border border-white/30 px-3 py-1 text-xs hover:bg-white/10"
                  onClick={() => { session.clear(); nav("/"); }}>Changer de compte</button>
              </>
            ) : <span className="text-white/70">Non connecté</span>}
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6"><Outlet /></main>
      <footer className="mx-auto max-w-7xl px-4 pb-8 text-xs text-slate-400">
        Hackathon AI-PRENEUR — challenge C1. Connexion de démonstration (choix d'un compte), pas une vraie authentification.
      </footer>
    </div>
  );
}
