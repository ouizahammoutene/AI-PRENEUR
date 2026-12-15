"""Métriques communes à l'entraînement (scripts/train_v1.py) et au Lab : une seule définition.
« Signalé » = REVIEW ou BLOCK. Une fraude = étiquette SYNTHÉTIQUE du jeu évalué."""
from __future__ import annotations

import numpy as np
import pandas as pd

from sim.fraud_holdout_families import HOLDOUT_FAMILIES


def binary_metrics(sev: np.ndarray, y: np.ndarray) -> dict:
    flag = sev >= 1
    tp = int((flag & (y == 1)).sum()); fp = int((flag & (y == 0)).sum())
    fn = int((~flag & (y == 1)).sum()); tn = int((~flag & (y == 0)).sum())
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    by_dec = {}
    for name, s in (("AUTHORIZE", 0), ("REVIEW", 1), ("BLOCK", 2)):
        by_dec[name] = {"fraude": int(((sev == s) & (y == 1)).sum()), "legitime": int(((sev == s) & (y == 0)).sum())}
    return {"precision": prec, "recall": rec, "f1": f1,
            "fraudes_signalees": tp, "legitimes_signales_a_tort": fp, "fraudes_manquees": fn,
            "legitimes_autorises": tn,
            "taux_fausses_alertes": fp / (fp + tn) if fp + tn else 0.0,
            "taux_alertes": float(flag.mean()),
            "matrice_confusion": {"vrai_fraude": {"signale": tp, "autorise": fn},
                                  "vrai_legitime": {"signale": fp, "autorise": tn}},
            "decisions_par_label": by_dec}


def per_family(sev, lab: pd.DataFrame) -> dict:
    out = {}
    fr = lab["is_fraud"].to_numpy() == 1
    for fam in sorted(lab.loc[fr, "fraud_family"].unique()):
        m = (lab["fraud_family"] == fam).to_numpy()
        att = lab.loc[m, "attack_id"].to_numpy()
        flagged = sev[m] >= 1
        att_hit = pd.Series(flagged).groupby(att).any()
        out[fam] = {"transactions": int(m.sum()), "rappel_transactions": float(flagged.mean()),
                    "bloquees": int((sev[m] == 2).sum()), "attaques": int(att_hit.size),
                    "attaques_detectees": int(att_hit.sum()), "reservee_au_test": fam in HOLDOUT_FAMILIES}
    return out


def hard_legit_report(sev, lab) -> dict:
    out = {}
    for t in sorted(x for x in lab["hard_legit_type"].unique() if x):
        m = (lab["hard_legit_type"] == t).to_numpy()
        out[t] = {"transactions": int(m.sum()), "signales_a_tort": int((sev[m] >= 1).sum()),
                  "taux_signales": float((sev[m] >= 1).mean())}
    return out


def pr_curve(score, y, n_points=120) -> dict:
    from sklearn.metrics import average_precision_score, precision_recall_curve
    p, r, t = precision_recall_curve(y, score)
    idx = np.unique(np.linspace(0, len(p) - 1, n_points).astype(int))
    return {"average_precision": float(average_precision_score(y, score)),
            "points": [{"recall": float(r[i]), "precision": float(p[i]),
                        "threshold": float(t[min(i, len(t) - 1)])} for i in idx]}
