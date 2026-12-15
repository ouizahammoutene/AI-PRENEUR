"""Registre des modèles et métriques : promotion = décision humaine, métriques cohérentes."""
import json

from engine.model_io import MODELS_DIR, PRODUCTION_POINTER


def test_single_production_model_with_human_approval():
    reg = json.loads((MODELS_DIR / "registry.json").read_text(encoding="utf-8"))
    prod = [r for r in reg if r["status"] == "production"]
    assert len(prod) == 1 and prod[0]["approved_by"] and prod[0]["synthetic_data"] is True
    ptr = json.loads(PRODUCTION_POINTER.read_text(encoding="utf-8"))
    assert ptr["version"] == prod[0]["version"] and (MODELS_DIR / ptr["path"]).exists()


def test_metrics_file_is_consistent():
    rep = json.loads((MODELS_DIR / "metrics_v1.json").read_text(encoding="utf-8"))
    assert "SYNTHÉTIQUES" in rep["avertissement"]
    n_test_fraud = rep["donnees"]["par_split"]["test"]["fraudes"]
    n_test = rep["donnees"]["par_split"]["test"]["transactions"]
    for name, s in rep["systemes"].items():
        t = s["test"]
        assert t["fraudes_signalees"] + t["fraudes_manquees"] == n_test_fraud, name
        assert t["fraudes_signalees"] + t["fraudes_manquees"] + t["legitimes_signales_a_tort"] + t["legitimes_autorises"] == n_test
        assert sum(v["transactions"] for v in s["test_par_famille"].values()) == n_test_fraud
