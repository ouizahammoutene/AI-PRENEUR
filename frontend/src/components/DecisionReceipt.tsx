import type { Decision, ScoreBreakdown } from "../api/types";

const SEV: Record<Decision, number> = { AUTHORIZE: 0, REVIEW: 1, BLOCK: 2 };
import { RULE_FR } from "../lib/format";
import DecisionBadge from "./DecisionBadge";

/** Reçu de décision : sépare la probabilité BRUTE du modèle, les seuils, le garde-fou qui a imposé un
 *  plancher et la décision finale. Le « score affiché » = max(probabilité, plancher) : jamais présenté seul. */
const POLICY_NOTE: Record<string, string> = {
  AMOUNT_EXTREME: "règle de politique métier (0 fraude sur 5 déclenchements en validation et en test) : impose un examen humain, ce n'est pas une détection statistique",
  BENEFICIARY_MISMATCH: "garde-fou : le compte bénéficiaire du QR n'est pas celui du commerçant",
  NEW_DEVICE_BURST: "garde-fou : rafale de paiements depuis un appareil récent (examen au 3ᵉ, blocage dès le 5ᵉ)",
};

function modelDecision(p: number, r: number, b: number): Decision {
  return p >= b ? "BLOCK" : p >= r ? "REVIEW" : "AUTHORIZE";
}

function Scale({ p, r, b }: { p: number; r: number; b: number }) {
  const x = (v: number) => `${Math.min(100, Math.max(0, v * 100))}%`;
  return (
    <div className="mt-2" aria-label="Probabilité du modèle et seuils">
      <div className="relative h-3 rounded-full bg-emerald-100">
        <div className="absolute inset-y-0 rounded-full bg-amber-200" style={{ left: x(r), width: `calc(${x(b)} - ${x(r)})` }} title="bande REVIEW" />
        <div className="absolute inset-y-0 right-0 rounded-r-full bg-red-200" style={{ left: x(b) }} title="zone BLOCK" />
        <div className="absolute -top-1 h-5 w-1 rounded bg-brand-700" style={{ left: x(p) }} title={`probabilité ${p.toFixed(3)}`} />
      </div>
      <div className="mt-1 flex justify-between text-[10px] text-slate-500 tabular-nums"><span>0</span>
        <span>bande REVIEW {r.toFixed(4)} – {b.toFixed(2)} (étroite : {((b - r) * 100).toFixed(1)} points)</span><span>1</span></div>
    </div>
  );
}

export default function DecisionReceipt({ sb, decision, title = "Reçu de décision" }: { sb: ScoreBreakdown | null | undefined; decision: Decision | null; title?: string }) {
  if (!sb) {
    return (
      <div className="card" data-testid="decision-receipt">
        <h2 className="font-semibold">{title}</h2>
        <p className="mt-2 text-sm text-slate-500">Historique synthétique initialisé : ce paiement n'a pas été scoré par le moteur (aucune probabilité, aucune décision enregistrée).</p>
      </div>);
  }
  const p = sb.probabilite_modele, r = sb.seuil_review, b = sb.seuil_block;
  const known = p !== null && r !== null && b !== null;
  const md = known ? modelDecision(p!, r!, b!) : null;
  const floors = sb.garde_fous_plancher ?? [];
  // « imposé » seulement si la règle change réellement la décision (modèle seul moins sévère que la décision finale)
  const imposed = md !== null && decision !== null && SEV[md] < SEV[decision];
  const floorTitle = floors.length === 0 || md === null ? "Garde-fou déclenché" : imposed ? "Garde-fou ayant imposé un plancher" : "Règle déclenchée (non déterminante)";
  return (
    <div className="card" data-testid="decision-receipt">
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-semibold">{title}</h2>
        <span className="flex items-center gap-2 text-sm">Décision finale <DecisionBadge decision={decision} /></span>
      </div>
      <dl className="mt-3 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
        <div><dt className="text-xs text-slate-500">Probabilité brute du modèle</dt>
          <dd className="font-mono tabular-nums" data-testid="receipt-proba">{p !== null ? p.toFixed(4) : <span className="font-sans text-slate-500">non enregistrée (paiement antérieur à la v1.1)</span>}</dd></div>
        <div><dt className="text-xs text-slate-500">Seuils appliqués</dt>
          <dd className="font-mono tabular-nums">{r !== null && b !== null ? `REVIEW ≥ ${r.toFixed(4)} · BLOCK ≥ ${b.toFixed(2)}` : <span className="font-sans text-slate-500">non enregistrés</span>}</dd></div>
        <div><dt className="text-xs text-slate-500">Décision du modèle seul</dt>
          <dd>{md ? <DecisionBadge decision={md} /> : <span className="text-slate-500">non calculable</span>}</dd></div>
        <div><dt className="text-xs text-slate-500" data-testid="receipt-floor-title">{floorTitle}</dt>
          <dd data-testid="receipt-floor">{sb.garde_fous_plancher === null ? <span className="text-slate-500">non enregistré</span>
            : floors.length === 0 ? "aucun" : floors.map((c) => RULE_FR[c] ?? c).join(" · ")}</dd></div>
      </dl>
      {known && <Scale p={p!} r={r!} b={b!} />}
      {floors.map((c) => POLICY_NOTE[c] && (
        <p key={c} className="note mt-2" data-testid={`receipt-note-${c}`}>
          <strong>{RULE_FR[c] ?? c}</strong> — {POLICY_NOTE[c]}.</p>))}
      <p className="mt-3 text-xs text-slate-500">
        Score affiché <span className="font-mono">{sb.score_affiche?.toFixed(4) ?? "—"}</span> = max(probabilité du modèle, plancher du garde-fou).
        Décision finale = la plus sévère des deux. Une alerte n'est jamais une fraude confirmée.
      </p>
    </div>
  );
}
