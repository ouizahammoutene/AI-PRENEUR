"""Configuration v1.1 des garde-fous (décision d'équipe, docs/ANALYSE_GARDE_FOUS.md).

Modèle NON réentraîné, seuils inchangés : seule la liste des règles qui imposent une décision change
(models/production.json, clé "configurations"). DONNÉES SYNTHÉTIQUES : les chiffres vérifiés ici
décrivent le prototype, pas une performance réelle.
"""
import json
import shutil

import pytest

from app.services import demo_service
from engine import model_io

DECIDES = ["AMOUNT_EXTREME", "BENEFICIARY_MISMATCH", "NEW_DEVICE_BURST"]
INITIAUX = ["AMOUNT_EXTREME", "BENEFICIARY_MISMATCH", "MULE_FANIN", "NEW_DEVICE_BURST"]


def _user(conn, uid):
    return dict(conn.execute("SELECT id, role, display_name, home_wilaya FROM users WHERE id=?", (uid,)).fetchone())


def test_production_uses_team_decided_guardrails_without_touching_the_model():
    b = model_io.load_production()
    assert sorted(b["floor_rules"]) == DECIDES and sorted(b["floor_rules_initiales"]) == INITIAUX
    raw = model_io.load_bundle(str(model_io.production_path()))
    assert sorted(raw["floor_rules"]) == INITIAUX            # le bundle en cache n'est pas modifié
    assert b["model"] is raw["model"]
    assert (b["review_threshold"], b["block_threshold"]) == (raw["review_threshold"], raw["block_threshold"])
    conf = model_io.current_configuration(b["version"])
    assert conf["decision"]["modele_reentraine"] is False and conf["decision"]["seuils_modifies"] is False


def test_published_metrics_of_current_configuration():
    rep = model_io.published_metrics()
    t = rep["systemes"][rep["production_system"]]["test"]
    assert (t["fraudes_signalees"], t["legitimes_signales_a_tort"], t["legitimes_autorises"], t["fraudes_manquees"]) == \
        (313, 22, 18227, 63)
    ini = rep["systemes"][rep["systeme_initial"]]["test"]     # configuration initiale conservée pour comparaison
    assert (ini["fraudes_signalees"], ini["legitimes_signales_a_tort"]) == (313, 52)
    assert rep["regles"]["signaux_non_bloquants"] == ["MULE_FANIN"]
    assert "SYNTHÉTIQUES" in rep["avertissement"]


def test_demo_60000_dzd_still_review_with_amount_extreme(db_path, demo):
    """Paiement de 60 000 DZD de la démo (flux HTTP réel, appareil habituel) : toujours REVIEW,
    raison « Montant extrême », aucun débit."""
    import uuid
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    h = lambda k: {"Authorization": "Bearer " + c.post("/api/demo/login", json={"user_id": demo[k]}).json()["session_token"]}  # noqa: E731
    hm, hp = h("Commerçant habituel"), h("Client habituel")
    import sqlite3
    with sqlite3.connect(db_path) as cx:
        dev = cx.execute("SELECT device_id FROM payments WHERE payer_user_id=? GROUP BY device_id "
                         "ORDER BY COUNT(*) DESC LIMIT 1", (demo["Client habituel"],)).fetchone()[0]
    before = c.get("/api/me", headers=hp).json()["wallet"]["balance_centimes"]
    req = c.post("/api/merchant/payment-requests", json={"amount_centimes": 6_000_000}, headers=hm).json()
    r = c.post(f"/api/pay/{req['token']}/confirm", headers=hp,
               json={"idempotency_key": str(uuid.uuid4()), "device_id": dev, "device_os": "Android"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["decision"] == "REVIEW" and body["status"] == "HELD_REVIEW", body
    assert any("Montant extrême" in x["label"] for x in body["reasons"]), body["reasons"]
    assert c.get("/api/me", headers=hp).json()["wallet"]["balance_centimes"] == before


def test_hard_case_new_device_burst_still_blocked(conn, demo):
    """Cas difficile officiel (rafale depuis un nouvel appareil) : toujours BLOQUÉ."""
    out = demo_service.run_hard_case(conn, _user(conn, demo["Client habituel"]))
    res = out["results"]
    assert res[-1]["decision"] == "BLOCK", [r["decision"] for r in res]
    assert any(x["code"] == "RULE_NEW_DEVICE_BURST" for x in res[-1]["reasons"])


@pytest.fixture
def models_tmp(tmp_path, monkeypatch):
    d = tmp_path / "models"
    shutil.copytree(model_io.MODELS_DIR, d)
    monkeypatch.setattr(model_io, "MODELS_DIR", d)
    monkeypatch.setattr(model_io, "PRODUCTION_POINTER", d / "production.json")
    return d


def test_configuration_survives_promotion_and_restore(conn, demo, models_tmp):
    from lab import registry
    analyst = _user(conn, demo["Analyste"])
    p0 = model_io.load_production()
    cfg = {"review_threshold": round(p0["review_threshold"], 4), "block_threshold": round(p0["block_threshold"], 4),
           "floor_rules": ["NEW_DEVICE_BURST"]}
    run = registry.create_run(conn, analyst, "reference", cfg)
    if not run["gate"]["passed"]:
        pytest.skip("contrôle automatique non réussi pour ce candidat")
    out = registry.promote(conn, analyst, run["id"], "Test (automatique)", True)
    assert model_io.load_production()["floor_rules"] == ["NEW_DEVICE_BURST"]   # le candidat promu garde SES règles
    ptr = json.loads((models_tmp / "production.json").read_text(encoding="utf-8"))
    assert "qrs-xgboost-v1" in ptr["configurations"]
    registry.restore(conn, analyst, out["previous"], "Test (automatique)", True)
    assert sorted(model_io.load_production()["floor_rules"]) == DECIDES        # retour arrière : décision conservée
