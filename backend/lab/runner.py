"""Lab : préparation d'un scénario puis rejeu sur le MÊME pipeline que la production.

prepare(scenario) : génère le dataset du scénario (sim.generate), calcule les features avec
  engine.feature_pipeline (même compute_features que la production), évalue les règles
  (engine.rules.evaluate) ; garde la fenêtre de test. Mis en cache (data/processed/lab/).
run(prepared, candidate) : score avec les modèles DÉJÀ entraînés (aucun ré-entraînement),
  compare les systèmes, analyse les erreurs. Ne modifie JAMAIS la production.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Optional

import joblib
import numpy as np
import pandas as pd

from engine import model_io
from engine import rules as R
from engine.features import FEATURE_NAMES
from engine.thresholds import combined_severity

from .metrics import binary_metrics, hard_legit_report, per_family, pr_curve
from .scenarios import SCENARIOS, scenario_key

PROJECT = Path(__file__).resolve().parents[2]
CACHE_DIR = PROJECT / "data" / "processed" / "lab"
SEV = {R.Decision.AUTHORIZE: 0, R.Decision.REVIEW: 1, R.Decision.BLOCK: 2}


def _cache_path(name: str) -> Path:
    raw = (PROJECT / "data" / "raw" / "transactions.csv").read_bytes()
    data_tag = hashlib.sha256(raw).hexdigest()[:8]
    return CACHE_DIR / f"{name}_{scenario_key(name)}_{data_tag}.joblib"


def prepare(name: str, use_cache: bool = True) -> dict:
    if name not in SCENARIOS:
        raise KeyError(name)
    path = _cache_path(name)
    if use_cache and path.exists():
        try:
            return joblib.load(path)
        except Exception:  # cache d'une autre version de pandas/joblib : on régénère
            path.unlink(missing_ok=True)
    from sim import config as C
    from sim.generate import build_dataset
    from .scenarios import make_injector
    t0 = time.time()
    ds = build_dataset(C.SimConfig(seed=C.DEFAULT_SEED), injector=make_injector(name))
    tx = ds["transactions"]
    tx = tx.assign(qr_age_seconds=tx["qr_age_seconds"].astype("Int64"))
    out = prepare_tables(name, tx, ds["labels"], ds["merchants"], ds["users"])
    out["prepared_seconds"] = round(time.time() - t0, 1)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(out, path, compress=3)
    return out


def prepare_tables(name: str, tx: pd.DataFrame, labels: pd.DataFrame, merchants: pd.DataFrame,
                   users: pd.DataFrame) -> dict:
    """Features (même pipeline que la production) + règles, restreints à la fenêtre de test."""
    from engine.feature_pipeline import build_feature_table
    F, txs = build_feature_table(tx, merchants, users, keep_transactions=True)
    lab = labels.set_index("tx_id").loc[F["tx_id"]].reset_index()
    te = (lab["split"] == "test").to_numpy()
    recs = F[FEATURE_NAMES].to_dict("records")
    hits = [[(h.code, SEV[h.decision], h.label) for h in R.evaluate(t, f)]
            for t, f, m in zip(txs, recs, te) if m]
    amounts = np.array([t.amount_centimes for t, m in zip(txs, te) if m])
    return {"scenario": name, "F": F.loc[te].reset_index(drop=True), "labels": lab.loc[te].reset_index(drop=True),
            "hits": hits, "amounts": amounts, "n_total": int(len(F))}


def _rule_sev(hits, floor: Optional[set]) -> np.ndarray:
    return np.array([max([s for c, s, _ in hs if floor is None or c in floor], default=0) for hs in hits])


def _metrics_json() -> dict:
    p = model_io.MODELS_DIR / "metrics_v1.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def run(prep: dict, candidate: Optional[dict] = None) -> dict:
    """candidate = {"review_threshold", "block_threshold", "floor_rules"} (modèle de production)."""
    prod = model_io.load_production()
    if prod is None:
        raise RuntimeError("Aucun modèle de production (lancer scripts/train_v1.py).")
    F, lab, hits = prep["F"], prep["labels"], prep["hits"]
    X = F[FEATURE_NAMES].to_numpy(dtype=float)
    y = lab["is_fraud"].to_numpy(dtype=int)
    p_xgb = prod["model"].predict_proba(X)[:, 1]
    zeros = np.zeros(len(y), dtype=int)
    mj = _metrics_json().get("systemes", {})
    systems: dict[str, dict] = {}
    rsev_all = _rule_sev(hits, None)
    systems["regles_seules"] = {"sev": rsev_all, "score": rsev_all / 2.0, "config": "toutes les règles"}
    hgb_path = model_io.MODELS_DIR / "qrs_hgb_v1_baseline.joblib"
    if hgb_path.exists() and mj.get("hgb_seul", {}).get("seuils"):
        th = mj["hgb_seul"]["seuils"]
        p_hgb = model_io.load_bundle(str(hgb_path))["model"].predict_proba(X)[:, 1]
        systems["hgb_seul"] = {"sev": combined_severity(p_hgb, zeros, th["review_threshold"], th["block_threshold"]),
                               "score": p_hgb, "config": th}
    if mj.get("xgboost_seul", {}).get("seuils"):
        th = mj["xgboost_seul"]["seuils"]
        systems["xgboost_seul"] = {"sev": combined_severity(p_xgb, zeros, th["review_threshold"], th["block_threshold"]),
                                   "score": p_xgb, "config": th}

    def combined(t_r, t_b, floor):
        rs = _rule_sev(hits, set(floor))
        flo = np.where(rs == 2, t_b, np.where(rs == 1, t_r, 0.0))
        return combined_severity(p_xgb, rs, t_r, t_b), np.maximum(p_xgb, flo)

    sev, sc = combined(prod["review_threshold"], prod["block_threshold"], prod["floor_rules"])
    systems["production"] = {"sev": sev, "score": sc, "config": {
        "version": prod["version"], "review_threshold": prod["review_threshold"],
        "block_threshold": prod["block_threshold"], "floor_rules": prod["floor_rules"]}}
    if candidate:
        cand = validate_candidate(candidate)
        sev, sc = combined(cand["review_threshold"], cand["block_threshold"], cand["floor_rules"])
        systems["candidat"] = {"sev": sev, "score": sc, "config": cand}

    scn = SCENARIOS.get(prep["scenario"], {"label": prep["scenario"], "description": ""})
    report = {"scenario": prep["scenario"], "scenario_label": scn["label"], "description": scn["description"],
              "avertissement": "Données synthétiques ; modèles non ré-entraînés ; fenêtre de test (jours 51-60).",
              "transactions": int(len(y)), "fraudes": int(y.sum()), "systemes": {}}
    for name, s in systems.items():
        report["systemes"][name] = {
            "config": s["config"], "metriques": binary_metrics(s["sev"], y),
            "par_famille": per_family(s["sev"], lab), "legitimes_difficiles": hard_legit_report(s["sev"], lab),
            "courbe_pr": pr_curve(s["score"], y, n_points=60) if 0 < y.sum() < len(y) else None}
    focus = "candidat" if "candidat" in systems else "production"
    report["analyse_erreurs"] = error_analysis(F, lab, hits, prep["amounts"], systems[focus]["sev"], focus)
    return report


def validate_candidate(c: dict) -> dict:
    try:
        t_r, t_b = float(c["review_threshold"]), float(c["block_threshold"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("Seuils du candidat manquants ou invalides.")
    if not (0 < t_r <= t_b <= 1):
        raise ValueError("Il faut 0 < seuil REVIEW ≤ seuil BLOCK ≤ 1.")
    floor = c.get("floor_rules", [])
    bad = [f for f in floor if f not in R.ALL_RULES]
    if bad:
        raise ValueError(f"Règles inconnues : {bad}")
    return {"review_threshold": t_r, "block_threshold": t_b, "floor_rules": sorted(set(floor))}


def error_analysis(F: pd.DataFrame, lab: pd.DataFrame, hits, amounts, sev: np.ndarray, focus: str) -> dict:
    y = lab["is_fraud"].to_numpy() == 1
    missed, caught, fp = y & (sev == 0), y & (sev >= 1), (~y) & (sev >= 1)
    # Features qui distinguent les fraudes manquées des fraudes attrapées (différence standardisée)
    contrast = []
    if missed.sum() >= 3 and caught.sum() >= 3:
        for f in FEATURE_NAMES:
            a, b = F.loc[missed, f].to_numpy(float), F.loc[caught, f].to_numpy(float)
            sd = np.sqrt((a.var() + b.var()) / 2) or 1.0
            contrast.append({"feature": f, "manquees": float(a.mean()), "attrapees": float(b.mean()),
                             "ecart_standardise": float((a.mean() - b.mean()) / sd)})
        contrast.sort(key=lambda d: -abs(d["ecart_standardise"]))
    ex = []
    for i in np.flatnonzero(missed)[:8]:
        ex.append({"tx_id": lab.loc[i, "tx_id"], "famille": lab.loc[i, "fraud_family"],
                   "montant_centimes": int(amounts[i]),
                   "appareil_connu": bool(F.loc[i, "device_known"]), "paiements_1h": int(F.loc[i, "payer_n_1h"]),
                   "montant_x_habituel": round(float(F.loc[i, "amount_ratio"]), 1),
                   "distance_precedent_km": round(float(F.loc[i, "dist_last_km"])),
                   "signaux": [lbl for _, _, lbl in hits[i]]})
    fp_types = lab.loc[fp, "hard_legit_type"].replace("", "ordinaire").value_counts().to_dict()
    fp_rules = pd.Series(["|".join(c for c, _, _ in hits[i]) or "(modèle seul)" for i in np.flatnonzero(fp)],
                         dtype=object).value_counts().to_dict()
    return {"systeme": focus, "fraudes_manquees": int(missed.sum()),
            "fraudes_manquees_par_famille": lab.loc[missed, "fraud_family"].value_counts().to_dict(),
            "features_distinctives": contrast[:6], "exemples_manques": ex,
            "fausses_alertes_par_type": fp_types, "fausses_alertes_par_regle": fp_rules}
