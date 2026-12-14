"""Le dataset et le modèle v1 sont figés : leurs empreintes doivent correspondre à MANIFEST_SHA256.json.

Un échec signifie qu'un CSV, un modèle, les métriques publiées ou la référence d'auto-contrôle ont
changé (régénération, réentraînement, fichier abîmé). Les chiffres de docs/METRICS.md, les captures
et le script de démo ne correspondraient plus. Ne régénérer le manifeste (scripts/make_manifest.py)
qu'après une décision explicite.
"""
import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = json.loads((ROOT / "MANIFEST_SHA256.json").read_text(encoding="utf-8"))


def test_manifest_covers_dataset_and_model():
    imm = MANIFEST["immuables"]
    assert {f"data/raw/{n}.csv" for n in ("transactions", "labels", "merchants", "users")} <= set(imm)
    assert {"models/qrs_xgboost_v1.joblib", "models/qrs_hgb_v1_baseline.joblib", "models/metrics_v1.json",
            "models/reference_qrs-xgboost-v1.json"} <= set(imm)
    assert all(len(h) == 64 for h in imm.values())


@pytest.mark.parametrize("rel", sorted(MANIFEST["immuables"]))
def test_immutable_file_unchanged(rel):
    p = ROOT / rel
    assert p.exists(), f"{rel} est absent"
    assert hashlib.sha256(p.read_bytes()).hexdigest() == MANIFEST["immuables"][rel], (
        f"{rel} a changé depuis le gel : le dataset ou le modèle n'est plus celui des métriques publiées")



def test_retained_guardrails_still_in_production():
    """La configuration décidée par l'équipe (3 garde-fous bloquants) doit rester active. Échoue si un
    réentraînement ou une promotion a écrasé models/production.json (section "configurations")."""
    from engine import model_io
    g = MANIFEST["garde_fous_retenus"]
    assert g["regles_bloquantes"] == ["AMOUNT_EXTREME", "BENEFICIARY_MISMATCH", "NEW_DEVICE_BURST"]
    prod = model_io.load_production()
    assert prod["version"] == g["version"], "le modèle de production n'est plus qrs-xgboost-v1"
    assert sorted(prod["floor_rules"]) == g["regles_bloquantes"], (
        f"garde-fous de production {sorted(prod['floor_rules'])} au lieu de {g['regles_bloquantes']} : "
        "models/production.json a été écrasé (réentraînement ou promotion) ; restaurer depuis Git")
