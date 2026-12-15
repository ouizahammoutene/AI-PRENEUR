import type { ReactNode } from "react";
import { useState } from "react";
import { session } from "../api/client";
import type { Role } from "../api/types";
import { AccountPicker } from "./Home";

const NEED: Record<Role, string> = { payer: "un compte client", merchant: "un compte commerçant", analyst: "le compte analyste" };

/** Affiche le choix de compte si la session de l'onglet n'a pas le bon rôle. */
export function RequireRole({ role, children }: { role: Role; children: ReactNode }) {
  const [, force] = useState(0);
  const s = session.get();
  if (s && s.role === role) return <>{children}</>;
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Connexion requise</h1>
      <p className="text-sm text-slate-600">Cette page nécessite {NEED[role]}. Choisissez un compte de démonstration :</p>
      <AccountPicker roles={[role]} onDone={() => force((x) => x + 1)} />
    </div>
  );
}
