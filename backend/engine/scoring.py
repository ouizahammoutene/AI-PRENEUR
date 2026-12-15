"""Moteur réel : features -> modèle (XGBoost, repli HistGradientBoosting) -> règles ->
décision à deux seuils -> explication en français.

Décision finale = la plus sévère entre (score du modèle vs seuils) et (règles).
Score affiché = max(probabilité du modèle, plancher des règles), plancher = seuil REVIEW
ou BLOCK selon la règle déclenchée. Une alerte n'est JAMAIS une fraude confirmée.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from . import rules as R
from .contract import Decision, Explanation, Reason, ScoreResult, Transaction
from .explain_templates import sentence
from .features import FEATURE_NAMES, compute_features, vector
from .thresholds import decision_from_score

TOP_K = 3


def model_proba(bundle: dict, X: np.ndarray) -> np.ndarray:
    return bundle["model"].predict_proba(X)[:, 1]


def contributions(bundle: dict, x: np.ndarray) -> Optional[np.ndarray]:
    """Contributions (log-odds) par feature pour UNE transaction (XGBoost uniquement)."""
    if bundle.get("backend") != "xgboost":
        return None
    import xgboost as xgb
    booster = bundle["model"].get_booster()
    c = booster.predict(xgb.DMatrix(x.reshape(1, -1), feature_names=FEATURE_NAMES), pred_contribs=True)
    return c[0, :-1]


def score(tx: Transaction, state: dict, bundle: Optional[dict]) -> ScoreResult:
    f = compute_features(tx, state)
    hits = R.evaluate(tx, f)
    floor_rules = set(bundle["floor_rules"]) if bundle is not None else None
    rule_dec = R.rules_decision(hits, floor_rules)
    if bundle is not None:
        t_r, t_b = bundle["review_threshold"], bundle["block_threshold"]
        x = np.array([vector(f)], dtype=float)
        p = float(model_proba(bundle, x)[0])
        model_dec = decision_from_score(p, t_r, t_b)
        version = bundle["version"]
    else:  # pas de modèle disponible : règles seules (dit explicitement)
        t_r, t_b, p, model_dec, version = 0.5, 0.9, 0.0, Decision.AUTHORIZE, "rules-only"
    decision = R.most_severe(model_dec, rule_dec)
    floor = {Decision.AUTHORIZE: 0.0, Decision.REVIEW: t_r, Decision.BLOCK: t_b}[rule_dec]
    final_score = float(min(1.0, max(p, floor)))

    reasons = []
    for h in hits:
        is_floor = floor_rules is None or h.code in floor_rules
        reasons.append(Reason(code=f"RULE_{h.code}" if is_floor else f"SIGNAL_{h.code}",
                              label=h.label if is_floor else f"Signal (non bloquant) : {h.label}",
                              weight=(1.0 if h.decision == Decision.BLOCK else 0.5) if is_floor else 0.1))
    if bundle is not None and decision != Decision.AUTHORIZE:   # pas de bruit sur les paiements autorisés
        contrib = contributions(bundle, x[0])
        if contrib is not None:
            seen = {r.label for r in reasons}
            n_added = 0
            for i in np.argsort(-contrib):
                if contrib[i] <= 0.15 or n_added >= TOP_K:
                    break
                name = FEATURE_NAMES[i]
                label = sentence(name, f)
                if not label or label in seen:   # jamais de phrase fausse ni de doublon
                    continue
                seen.add(label)
                n_added += 1
                reasons.append(Reason(code=f"MODEL_{name.upper()}", label=label, weight=round(float(contrib[i]), 3)))
    if decision == Decision.AUTHORIZE:
        summary = "Aucun signal de fraude suffisant : paiement autorisé."
    else:
        src = []
        if rule_dec != Decision.AUTHORIZE:
            src.append("règles métier")
        if model_dec != Decision.AUTHORIZE:
            src.append(f"modèle (score {p:.2f})")
        verb = "bloqué" if decision == Decision.BLOCK else "mis en examen"
        summary = (f"Paiement {verb} par : {', '.join(src)}. Alerte à examiner : ce n'est pas une "
                   f"fraude confirmée tant qu'un analyste ne l'a pas qualifiée.")
    floor_codes = [h.code for h in hits if rule_dec != Decision.AUTHORIZE and h.decision == rule_dec
                   and (floor_rules is None or h.code in floor_rules)]
    feats = {n: (None if not np.isfinite(v) else float(v)) for n, v in zip(FEATURE_NAMES, vector(f))}
    return ScoreResult(
        transaction_id=tx.transaction_id, score=final_score, decision=decision,
        explanation=Explanation(reasons=reasons, summary=summary), model_version=version,
        review_threshold=t_r, block_threshold=t_b,
        model_proba=p if bundle is not None else None, rule_floor=floor_codes, features=feats,
    )
