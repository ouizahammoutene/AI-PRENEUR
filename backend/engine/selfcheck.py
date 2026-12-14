"""Auto-contrôle du modèle de production sur la machine courante.

À l'entraînement, on enregistre les scores de 2 000 transactions du jeu de test
(models/reference_<version>.json). Ici, on RECALCULE leurs features depuis data/raw (même pipeline)
et on les rescore avec le modèle chargé. Un écart révèle une différence d'environnement
(version de XGBoost/scikit-learn/pandas, plateforme) : le modèle fourni n'est alors pas fiable sur
cette machine et il faut le réentraîner localement (scripts/train_v1.py).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import model_io
from .feature_pipeline import build_feature_table, load_raw
from .features import FEATURE_NAMES

TOLERANCE = 1e-4
N_REF = 2000


def reference_path(version: str) -> Path:
    return model_io.MODELS_DIR / f"reference_{version}.json"


def write_reference(bundle: dict, F, tx_ids: list[str]) -> Path:
    sub = F.set_index("tx_id").loc[tx_ids]
    p = bundle["model"].predict_proba(sub[FEATURE_NAMES].to_numpy(dtype=float))[:, 1]
    out = reference_path(bundle["version"])
    out.write_text(json.dumps({"version": bundle["version"], "tx_ids": tx_ids,
                               "proba": [float(x) for x in p]}), encoding="utf-8")
    return out


def environment() -> dict:
    import platform
    import sys
    env = {"python": sys.version.split()[0], "plateforme": platform.platform()}
    for mod in ("xgboost", "sklearn", "pandas", "numpy", "fastapi", "pydantic", "joblib"):
        try:
            env[mod] = __import__(mod).__version__
        except Exception as e:  # pragma: no cover
            env[mod] = f"absent ({e.__class__.__name__})"
    return env


def run(raw_dir: Path) -> dict:
    bundle = model_io.load_production()
    if bundle is None:
        return {"ok": False, "raison": "aucun modèle de production"}
    # Le modèle dérivé du Lab réutilise le modèle d'origine : on contrôle avec sa référence.
    ref_path = reference_path(bundle.get("derived_from") or bundle["version"])
    if not ref_path.exists():
        return {"ok": False, "raison": f"référence absente : {ref_path.name}"}
    ref = json.loads(ref_path.read_text(encoding="utf-8"))
    tx, m, u = load_raw(raw_dir)
    F = build_feature_table(tx, m, u).set_index("tx_id")
    missing = [t for t in ref["tx_ids"] if t not in F.index]
    if missing:
        return {"ok": False, "raison": f"{len(missing)} transactions de référence absentes des données"}
    p = bundle["model"].predict_proba(F.loc[ref["tx_ids"], FEATURE_NAMES].to_numpy(dtype=float))[:, 1]
    r = np.array(ref["proba"])
    t_r = bundle["review_threshold"]
    diff = np.abs(p - r)
    flips = int(((p >= t_r) != (r >= t_r)).sum())
    ok = bool(diff.max() <= TOLERANCE)
    return {"ok": ok, "version": bundle["version"], "transactions": len(r), "ecart_max": float(diff.max()),
            "decisions_changees": flips,
            "raison": "prédictions identiques à l'entraînement" if ok else
            "les prédictions diffèrent de celles de l'entraînement sur cette machine"}
