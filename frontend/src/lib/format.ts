const nf0 = new Intl.NumberFormat("fr-FR");

/** Montant en centimes (entier) -> "1 850,00 DZD". L'argent n'est jamais manipulé en float côté client. */
export function dzd(centimes: number | null | undefined): string {
  if (centimes === null || centimes === undefined) return "—";
  const neg = centimes < 0;
  const abs = Math.abs(centimes);
  const s = `${nf0.format(Math.trunc(abs / 100))},${String(abs % 100).padStart(2, "0")}`;
  return `${neg ? "−" : ""}${s} DZD`;
}

/** Saisie "1850", "1 850,5" ou "1850.50" -> centimes (entier) ; null si invalide. */
export function parseDzdToCentimes(input: string): number | null {
  const s = input.replace(/\s/g, "").replace(",", ".");
  if (!/^\d+(\.\d{1,2})?$/.test(s)) return null;
  const [ent, dec = ""] = s.split(".");
  const c = Number(ent) * 100 + Number((dec + "00").slice(0, 2));
  return Number.isSafeInteger(c) && c > 0 ? c : null;
}

export const num = (x: number) => nf0.format(x);
export const pct = (x: number, d = 1) => `${(100 * x).toFixed(d).replace(".", ",")} %`;
export const dec = (x: number | null | undefined, d = 3) => (x === null || x === undefined ? "—" : x.toFixed(d).replace(".", ","));

export function dt(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleString("fr-FR", { timeZone: "Africa/Algiers", day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export const STATUS_FR: Record<string, string> = {
  SETTLED: "Payé", HELD_REVIEW: "En examen", BLOCKED: "Bloqué", REJECTED_FUNDS: "Solde insuffisant",
  PENDING: "En attente du client", USED: "Utilisé", EXPIRED: "Expiré", CANCELLED: "Annulé",
};
export const VERDICT_FR: Record<string, string> = {
  CONFIRMED_FRAUD: "Fraude confirmée", LEGITIMATE: "Légitime (fausse alerte)", TRANSFERRED: "Transmis",
};
export const FAMILY_FR: Record<string, string> = {
  static_qr_swap: "QR statique détourné", burst_new_device: "Rafale depuis un nouvel appareil (cas difficile)",
  mule_fanin: "Compte mule (fan-in)", unusual_amount: "Montant inhabituel",
  beneficiary_mismatch_dynamic: "Bénéficiaire différent (QR dynamique)", impossible_travel: "Trajet impossible",
  new_phone: "Nouveau téléphone", small_burst_known: "Petite rafale, appareil connu", big_purchase: "Gros achat",
  traveler: "Voyageur", new_popular_merchant: "Nouveau commerce populaire",
};
export const SYSTEM_FR: Record<string, string> = {
  regles_seules: "Règles seules (baseline)", hgb_seul: "HistGradientBoosting (baseline ML)",
  xgboost_seul: "XGBoost seul", xgboost_plus_regles: "XGBoost + 4 garde-fous (config. initiale)",
  xgboost_plus_garde_fous: "XGBoost + 3 garde-fous (production)",
  hgb_plus_regles: "HistGradientBoosting + garde-fous (production)",
  production: "Production actuelle", candidat: "Candidat (Lab)",
};
export const RULE_FR: Record<string, string> = {
  BENEFICIARY_MISMATCH: "Bénéficiaire ≠ compte du commerçant", NEW_DEVICE_BURST: "Rafale depuis un appareil récent",
  IMPOSSIBLE_TRAVEL: "Trajet impossible", AMOUNT_EXTREME: "Montant extrême (politique)",
  AMOUNT_UNUSUAL: "Montant inhabituel", MULE_FANIN: "Compte mule (fan-in)",
};
