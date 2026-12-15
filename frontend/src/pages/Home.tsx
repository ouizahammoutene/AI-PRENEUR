import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, login } from "../api/client";
import type { DemoAccount, Role } from "../api/types";
import { ErrorBox } from "../components/MetricCards";

export const HOME_BY_ROLE: Record<Role, string> = { merchant: "/commercant", payer: "/client", analyst: "/analyste" };

export function AccountPicker({ roles, onDone }: { roles?: Role[]; onDone: (role: Role) => void }) {
  const [accounts, setAccounts] = useState<DemoAccount[]>([]);
  const [other, setOther] = useState("");
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api<DemoAccount[]>("/api/demo/accounts").then(setAccounts).catch((e) => setErr(e.message)); }, []);
  const go = async (id: string) => {
    setErr(null);
    try {
      const s = await login(id.trim());
      if (roles && !roles.includes(s.role)) { setErr("Ce compte n'a pas le bon rôle pour cette page."); return; }
      onDone(s.role);
    } catch (e) { setErr((e as Error).message); }
  };
  const shown = accounts.filter((a) => !roles || roles.includes(a.role));
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {shown.map((a) => (
          <button key={a.user_id} onClick={() => go(a.user_id)} data-testid={`login-${a.user_id}`}
            className="card text-left transition hover:border-brand-600 hover:shadow-md">
            <div className="text-xs font-semibold tracking-wide text-brand-700 uppercase">{a.label}</div>
            <div className="mt-1 font-semibold">{a.display_name} <span className="text-slate-400">({a.user_id})</span></div>
            <div className="mt-1 text-xs text-slate-500">{a.description}</div>
          </button>
        ))}
      </div>
      <form className="flex max-w-md gap-2" onSubmit={(e) => { e.preventDefault(); if (other) void go(other); }}>
        <input className="input" placeholder="Autre identifiant (ex. P00123, M00042)" value={other} onChange={(e) => setOther(e.target.value)} />
        <button className="btn-ghost" type="submit">Se connecter</button>
      </form>
      <ErrorBox error={err} />
    </div>
  );
}

export default function Home() {
  const nav = useNavigate();
  return (
    <div className="space-y-6">
      <div className="card bg-gradient-to-br from-brand-900 to-brand-700 text-white">
        <div className="text-xs font-semibold tracking-wide text-white/70 uppercase">QR Sentinel · premier module de BANK SENTINEL</div>
        <h1 className="mt-1 text-2xl font-bold">Paiement QR instantané, avec détection de fraude intégrée</h1>
        <p className="mt-2 max-w-3xl text-sm text-white/85">
          Le commerçant crée une demande, le client scanne le QR et confirme, le serveur relit montant et commerçant,
          le moteur décide <strong>Autoriser / Examiner / Bloquer</strong>. Seul un paiement autorisé déplace de l'argent
          entre portefeuilles simulés. Chaque alerte arrive dans la file de l'analyste.
        </p>
        <p className="mt-3 text-xs text-white/70">Astuce : ouvrez un onglet par rôle (commerçant, client, analyste) — la session est propre à chaque onglet.</p>
      </div>
      <h2 className="text-lg font-semibold">Choisir un compte de démonstration</h2>
      <AccountPicker onDone={(role) => nav(HOME_BY_ROLE[role])} />
    </div>
  );
}
