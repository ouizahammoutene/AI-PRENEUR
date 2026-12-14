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


def production_path() -> Optional[Path]:
    env = os.environ.get("QRS_MODEL_PATH")
    if env:
        return Path(env)
    if PRODUCTION_POINTER.exists():
        return MODELS_DIR / json.loads(PRODUCTION_POINTER.read_text(encoding="utf-8"))["path"]
    return None


@lru_cache(maxsize=4)
def load_bundle(path: str) -> dict:
    return joblib.load(path)


def load_production() -> Optional[dict]:
    p = production_path()
    if p is None or not p.exists():
        return None
    return load_bundle(str(p))
