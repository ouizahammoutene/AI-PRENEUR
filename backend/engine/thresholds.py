"""Décision à deux seuils + choix des seuils sur la VALIDATION uniquement.

Politique (hypothèse d'équipe, modifiable dans le Lab) :
  - REVIEW : seuil qui maximise le F1 des paiements signalés (REVIEW ou BLOCK), sous la
    contrainte d'un volume d'alertes <= MAX_ALERT_RATE (capacité des analystes) ;
  - BLOCK  : plus petit seuil >= REVIEW dont la précision des BLOCK atteint
    BLOCK_MIN_PRECISION (bloquer un client légitime coûte cher). Sinon : seules les
    règles bloquent (seuil 1.0).
"""
from __future__ import annotations

import numpy as np

from .contract import Decision

MAX_ALERT_RATE = 0.03
BLOCK_MIN_PRECISION = 0.95
SEV = np.array([0, 1, 2])  # AUTHORIZE, REVIEW, BLOCK


def decision_from_score(score: float, review_threshold: float, block_threshold: float) -> Decision:
    if score >= block_threshold:
        return Decision.BLOCK
    if score >= review_threshold:
        return Decision.REVIEW
    return Decision.AUTHORIZE


def combined_severity(proba: np.ndarray, rule_sev: np.ndarray, t_r: float, t_b: float) -> np.ndarray:
    model_sev = np.where(proba >= t_b, 2, np.where(proba >= t_r, 1, 0))
    return np.maximum(model_sev, rule_sev)


def select_thresholds(proba, rule_sev, y, max_alert_rate: float = MAX_ALERT_RATE,
                      block_min_precision: float = BLOCK_MIN_PRECISION) -> dict:
    proba, rule_sev, y = np.asarray(proba, float), np.asarray(rule_sev, int), np.asarray(y, int)
    cands = np.unique(np.quantile(proba, np.linspace(0.80, 1.0, 801)))
    cands = np.unique(np.concatenate([cands, np.linspace(0.01, 0.99, 99)]))
    best = None
    for t in cands:
        flag = (proba >= t) | (rule_sev >= 1)
        rate = flag.mean()
        if rate > max_alert_rate:
            continue
        tp = int((flag & (y == 1)).sum())
        prec = tp / max(1, flag.sum())
        rec = tp / max(1, (y == 1).sum())
        f1 = 0 if tp == 0 else 2 * prec * rec / (prec + rec)
        if best is None or f1 > best[1] + 1e-12:
            best = (float(t), f1, rate)
    if best is None:  # les règles seules dépassent déjà le budget
        best = (1.0, 0.0, float((rule_sev >= 1).mean()))
    t_r = best[0]
    t_b = 1.0
    for t in sorted(c for c in cands if c >= t_r):
        blk = (proba >= t) | (rule_sev >= 2)
        if blk.sum() == 0:
            continue
        if (y[blk] == 1).mean() >= block_min_precision:
            t_b = float(t)
            break
    return {"review_threshold": t_r, "block_threshold": max(t_b, t_r),
            "policy": {"max_alert_rate": max_alert_rate, "block_min_precision": block_min_precision},
            "val_f1_flagged": best[1], "val_alert_rate": best[2]}
