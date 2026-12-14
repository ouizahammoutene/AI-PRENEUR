"""Contrôle automatique AVANT promotion (la promotion exige en plus une validation humaine).

Critères (hypothèses d'équipe, sur le scénario de référence uniquement) :
  - rappel du candidat >= rappel de la production - 0,02 ;
  - légitimes signalés à tort <= production x 1,2 + 5 ;
  - précision des BLOCK du candidat >= min(0,90 ; celle de la production) (bloquer à tort coûte cher).
"""
from __future__ import annotations

MAX_RECALL_DROP = 0.02
MAX_FP_FACTOR, MAX_FP_SLACK = 1.2, 5
MIN_BLOCK_PRECISION = 0.90


def block_precision(m: dict) -> float:
    b = m["decisions_par_label"]["BLOCK"]
    n = b["fraude"] + b["legitime"]
    return b["fraude"] / n if n else 1.0


def evaluate_gate(scenario: str, candidate: dict, production: dict) -> dict:
    checks = []
    ok_scn = scenario == "reference"
    checks.append({"critere": "Évalué sur le scénario de référence", "ok": ok_scn, "valeur": scenario})
    checks.append({"critere": f"Rappel ≥ production − {MAX_RECALL_DROP:.2f}",
                   "ok": candidate["recall"] >= production["recall"] - MAX_RECALL_DROP,
                   "valeur": f"{candidate['recall']:.3f} vs {production['recall']:.3f}"})
    lim = production["legitimes_signales_a_tort"] * MAX_FP_FACTOR + MAX_FP_SLACK
    checks.append({"critere": f"Fausses alertes ≤ production × {MAX_FP_FACTOR} + {MAX_FP_SLACK}",
                   "ok": candidate["legitimes_signales_a_tort"] <= lim,
                   "valeur": f"{candidate['legitimes_signales_a_tort']} (limite {lim:.0f})"})
    bp, bp_prod = block_precision(candidate), block_precision(production)
    need = min(MIN_BLOCK_PRECISION, bp_prod)
    checks.append({"critere": f"Précision des BLOCK ≥ min({MIN_BLOCK_PRECISION:.2f} ; production)", "ok": bp >= need - 1e-12,
                   "valeur": f"{bp:.3f} (exigé {need:.3f})"})
    return {"passed": all(c["ok"] for c in checks), "checks": checks,
            "note": "Contrôle automatique nécessaire mais pas suffisant : la promotion exige une validation humaine. "
                    "Attention : le scénario de référence porte sur la fenêtre de test ; des seuils réglés ici "
                    "sont réglés sur le test, ses métriques ne sont donc plus une évaluation indépendante."}
