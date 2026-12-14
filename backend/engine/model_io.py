"""Chargement / sauvegarde du modèle de production (.joblib) et pointeur de production."""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Optional

import joblib

# QRS_MODELS_DIR : dossier de modèles alternatif (tests de bout en bout isolés).
MODELS_DIR = Path(os.environ.get("QRS_MODELS_DIR", Path(__file__).resolve().parents[2] / "models"))
PRODUCTION_POINTER = MODELS_DIR / "production.json"


def save_bundle(bundle: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, path, compress=3)


def production_pointer() -> dict:
    """Contenu de models/production.json ({} s'il est absent)."""
    if PRODUCTION_POINTER.exists():
        return json.loads(PRODUCTION_POINTER.read_text(encoding="utf-8"))
    return {}


def production_path() -> Optional[Path]:
    env = os.environ.get("QRS_MODEL_PATH")
    if env:
        return Path(env)
    ptr = production_pointer()
    return MODELS_DIR / ptr["path"] if ptr else None


def current_configuration(version: str) -> Optional[dict]:
    """Configuration décidée par l'équipe pour une version de modèle (production.json,
    clé "configurations") : garde-fous bloquants + métriques mesurées. Le modèle (.joblib)
    n'est pas modifié : seule la liste des règles qui imposent une décision change."""
    if os.environ.get("QRS_MODEL_PATH"):
        return None
    return production_pointer().get("configurations", {}).get(version)


@lru_cache(maxsize=4)
def load_bundle(path: str) -> dict:
    return joblib.load(path)


def load_production() -> Optional[dict]:
    p = production_path()
    if p is None or not p.exists():
        return None
    bundle = load_bundle(str(p))
    conf = current_configuration(bundle["version"])
    if conf is None:
        return bundle
    # copie : le bundle mis en cache n'est jamais modifié
    return {**bundle, "floor_rules": list(conf["floor_rules"]), "configuration": conf["nom"],
            "floor_rules_initiales": list(bundle["floor_rules"])}


def published_metrics() -> Optional[dict]:
    """Rapport de métriques publié : metrics_v1.json (figé, issu de l'entraînement) complété,
    si l'équipe a changé les garde-fous, par les métriques MESURÉES de la configuration courante.
    Le système initial reste affiché pour comparaison."""
    p = MODELS_DIR / "metrics_v1.json"
    if not p.exists():
        return None
    rep = json.loads(p.read_text(encoding="utf-8"))
    b = production_path()
    ptr = production_pointer()
    conf = current_configuration(ptr.get("version", "")) if b is not None else None
    if conf is None:
        return rep
    m = conf["metriques"]
    rep["systeme_initial"] = rep["production_system"]
    rep["production_system"] = m["cle"]
    rep["systemes"][m["cle"]] = m["systeme"]
    rep["regles"]["garde_fous_initiaux"] = rep["regles"]["garde_fous"]
    rep["regles"]["garde_fous"] = list(conf["floor_rules"])
    rep["regles"]["signaux_non_bloquants"] = [c for c in rep["regles"]["garde_fous_initiaux"] if c not in conf["floor_rules"]]
    rep["analyse_erreurs"] = m["analyse_erreurs"]
    rep["points_de_fonctionnement_test"] = m["points_de_fonctionnement_test"]
    rep["configuration"] = {k: conf[k] for k in ("nom", "decision") if k in conf}
    rep["configuration"]["version"] = ptr["version"]
    return rep
