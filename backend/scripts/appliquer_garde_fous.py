"""Change la liste des GARDE-FOUS BLOQUANTS du modèle de production, sans réentraîner.

Décision d'équipe (voir docs/ANALYSE_GARDE_FOUS.md). Le modèle (.joblib) n'est PAS modifié ;
les seuils doivent rester ceux qu'on re-choisit sur la VALIDATION (sinon arrêt). Le script mesure
la nouvelle configuration (validation + test, DONNÉES SYNTHÉTIQUES) et l'écrit dans
models/production.json, clé "configurations". Les règles retirées restent affichées comme
« Signal (non bloquant) ».

Depuis backend/ :
    python scripts/appliquer_garde_fous.py --garde-fous AMOUNT_EXTREME,BENEFICIARY_MISMATCH,NEW_DEVICE_BURST \
        --nom "v1.1 (A + AMOUNT_EXTREME)" --decide-par "Equipe QR Sentinel" --raison "..." [--ecrire]
Sans --ecrire : affiche seulement les chiffres.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from engine import model_io, rules as R  # noqa: E402
from engine.feature_pipeline import build_feature_table, load_raw  # noqa: E402
from engine.features import FEATURE_NAMES  # noqa: E402
from engine.thresholds import combined_severity, select_thresholds  # noqa: E402
from lab.metrics import binary_metrics, hard_legit_report, per_family, pr_curve  # noqa: E402
from scripts.train_v1 import RAW, rule_hits, severity  # noqa: E402


def mesurer(floor: list[str]) -> tuple[dict, dict]:
    ptr = model_io.production_pointer()
    bundle = model_io.load_bundle(str(model_io.MODELS_DIR / ptr["path"]))   # bundle brut, sans configuration
    tx, merchants, users = load_raw(RAW)
    labels = pd.read_csv(RAW / "labels.csv", keep_default_na=False)
    F, txs = build_feature_table(tx, merchants, users, keep_transactions=True)
    lab = labels.set_index("tx_id").loc[F["tx_id"]].reset_index()
    y = lab["is_fraud"].to_numpy(dtype=int)
    split = lab["split"].to_numpy()
    va, te = split == "val", split == "test"
    hits = rule_hits(txs, F)
    rsev = severity(hits, set(floor))
    proba = bundle["model"].predict_proba(F[FEATURE_NAMES].to_numpy(dtype=float))[:, 1]
    th = select_thresholds(proba[va], rsev[va], y[va])
    t_r, t_b = bundle["review_threshold"], bundle["block_threshold"]
    if abs(th["review_threshold"] - t_r) > 1e-12 or abs(th["block_threshold"] - t_b) > 1e-12:
        raise SystemExit(f"ARRÊT : les seuils re-choisis sur la validation changent ({th['review_threshold']:.4f} / "
                         f"{th['block_threshold']:.4f} au lieu de {t_r:.4f} / {t_b:.4f}). Décision d'équipe nécessaire.")
    sev = combined_severity(proba, rsev, t_r, t_b)
    score = np.maximum(proba, np.where(rsev == 2, t_b, np.where(rsev == 1, t_r, 0.0)))
    systeme = {"seuils": {**th, "source": "re-choisis sur la validation (identiques à ceux de l'entraînement)"},
               "validation": binary_metrics(sev[va], y[va]), "test": binary_metrics(sev[te], y[te]),
               "test_par_famille": per_family(sev[te], lab[te]),
               "test_legitimes_difficiles": hard_legit_report(sev[te], lab[te]),
               "test_courbe_pr": pr_curve(score[te], y[te])}
    codes = np.array(["|".join(h.code for h in hs) for hs, m in zip(hits, te) if m])
    fp = (sev[te] >= 1) & (y[te] == 0)
    erreurs = {"fausses_alertes_par_regle": pd.Series([c or "(modèle seul)" for c in codes[fp]]).value_counts().to_dict(),
               "fraudes_manquees_par_famille": lab[te].loc[(sev[te] == 0) & (y[te] == 1), "fraud_family"].value_counts().to_dict(),
               "note": "Règles listées = règles présentes sur la transaction ; une règle non bloquante ne cause pas l'alerte."}
    ops = []
    for t in (0.02, 0.05, 0.10, t_r, 0.50, 0.80, 0.95):
        m = binary_metrics(combined_severity(proba[te], rsev[te], t, max(t, t_b)), y[te])
        ops.append({"seuil_review": float(t), "fraudes_signalees": m["fraudes_signalees"],
                    "fraudes_manquees": m["fraudes_manquees"], "legitimes_signales_a_tort": m["legitimes_signales_a_tort"],
                    "precision": m["precision"], "rappel": m["recall"], "retenu": bool(t == t_r)})
    return ptr, {"cle": "xgboost_plus_garde_fous", "systeme": systeme, "analyse_erreurs": erreurs,
                 "points_de_fonctionnement_test": ops}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--garde-fous", required=True)
    ap.add_argument("--nom", required=True)
    ap.add_argument("--decide-par", required=True)
    ap.add_argument("--raison", required=True)
    ap.add_argument("--ecrire", action="store_true")
    a = ap.parse_args(argv)
    floor = sorted({c.strip() for c in a.garde_fous.split(",") if c.strip()})
    bad = [c for c in floor if c not in R.ALL_RULES]
    if bad:
        raise SystemExit(f"règles inconnues : {bad}")
    ptr, met = mesurer(floor)
    t = met["systeme"]["test"]
    print(f"garde-fous {floor} -> test TP={t['fraudes_signalees']} FP={t['legitimes_signales_a_tort']} "
          f"TN={t['legitimes_autorises']} FN={t['fraudes_manquees']} (données synthétiques)")
    if not a.ecrire:
        print("(aperçu seulement : ajouter --ecrire pour modifier models/production.json)")
        return 0
    confs = ptr.get("configurations", {})
    confs[ptr["version"]] = {"nom": a.nom, "floor_rules": floor,
                             "decision": {"decide_par": a.decide_par, "date": datetime.now().isoformat(timespec="seconds"),
                                          "raison": a.raison, "analyse": "docs/ANALYSE_GARDE_FOUS.md",
                                          "modele_reentraine": False, "seuils_modifies": False},
                             "metriques": met}
    out = {"version": ptr["version"], "path": ptr["path"], "configurations": confs}
    model_io.PRODUCTION_POINTER.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"écrit : {model_io.PRODUCTION_POINTER}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
