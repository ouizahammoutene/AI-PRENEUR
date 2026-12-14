"""Lab : même pipeline que la production, aucune modification de la production, contrôle avant
promotion + validation humaine, paramètres de scénario appliqués, rôles."""
import json
import shutil

import pytest

from app.errors import ServiceError
from engine import model_io


@pytest.fixture
def models_tmp(tmp_path, monkeypatch):
    """Copie isolée de models/ : les tests de promotion ne touchent pas aux vrais fichiers."""
    d = tmp_path / "models"
    shutil.copytree(model_io.MODELS_DIR, d)
    monkeypatch.setattr(model_io, "MODELS_DIR", d)
    monkeypatch.setattr(model_io, "PRODUCTION_POINTER", d / "production.json")
    return d


def _users(conn, demo):
    f = lambda k: dict(conn.execute("SELECT id, role FROM users WHERE id=?", (demo[k],)).fetchone())  # noqa: E731
    return f("Analyste"), f("Client habituel"), f("Commerçant habituel")


def test_lab_replay_reproduces_published_production_metrics(raw_tables):
    """Rejouer le Lab sur le jeu de test PRINCIPAL redonne exactement les métriques publiées
    (features, règles, modèle et seuils identiques à ceux de l'évaluation)."""
    import pandas as pd
    from app import config
    from lab import runner
    tx, m, u = raw_tables
    labels = pd.read_csv(config.RAW_DIR / "labels.csv", keep_default_na=False)
    prep = runner.prepare_tables("principal", tx, labels, m, u)
    pub = model_io.published_metrics()          # metrics_v1.json + configuration courante (production.json)
    rep = runner.run(prep)
    pairs = [("production", pub["production_system"]), ("xgboost_seul", "xgboost_seul"),
             ("hgb_seul", "hgb_seul"), ("regles_seules", "regles_seules")]
    if pub.get("systeme_initial"):
        # la configuration initiale (figée dans metrics_v1.json) reste reproductible : rejouée comme candidat
        bundle = model_io.load_production()
        rep_init = runner.run(prep, {"review_threshold": bundle["review_threshold"], "block_threshold": bundle["block_threshold"],
                                     "floor_rules": bundle["floor_rules_initiales"]})
        rep["systemes"]["initial"] = rep_init["systemes"]["candidat"]
        pairs.append(("initial", pub["systeme_initial"]))
    for lab_name, pub_name in pairs:
        a, b = rep["systemes"][lab_name]["metriques"], pub["systemes"][pub_name]["test"]
        for k in ("fraudes_signalees", "legitimes_signales_a_tort", "fraudes_manquees"):
            assert a[k] == b[k], (lab_name, k, a[k], b[k])


def test_scenario_parameters_are_applied():
    from lab import runner
    p = runner.prepare("rafale_lente")
    lab, F = p["labels"], p["F"]
    burst = lab["fraud_family"] == "burst_new_device"
    assert set(lab.loc[lab.is_fraud == 1, "fraud_family"]) == {"burst_new_device"}
    follow = burst & (F["device_known"] == 1)            # paiements après le premier de la rafale
    # chaque paiement suivant arrive >= 10 min après le premier paiement de l'appareil (écarts 600-1500 s)
    assert follow.sum() > 20 and (F.loc[follow, "device_age_h"] >= 600 / 3600 - 1e-9).all()
    ref = runner.prepare("reference")
    rb = (ref["labels"]["fraud_family"] == "burst_new_device") & (ref["F"]["device_known"] == 1)
    assert (ref["F"].loc[rb, "device_age_h"] < 600 / 3600).mean() > 0.3   # standard : bien plus rapide


def test_run_and_promotion_flow(conn, demo, models_tmp):
    from lab import registry
    analyst, payer, merchant = _users(conn, demo)
    before = {f: (models_tmp / f).read_bytes() for f in ("production.json", "registry.json")}
    db_before = conn.execute("SELECT version, status FROM model_registry").fetchall()

    weak = registry.create_run(conn, analyst, "reference", {"review_threshold": 0.99, "block_threshold": 0.99,
                                                              "floor_rules": []})
    assert weak["gate"]["passed"] is False
    other = registry.create_run(conn, analyst, "rafale_lente", {"review_threshold": 0.10, "block_threshold": 0.5,
                                                                  "floor_rules": ["NEW_DEVICE_BURST"]})
    assert other["gate"]["passed"] is False                    # hors scénario de référence
    # Candidat = configuration de production : le contrôle passe par construction, sur toute machine.
    prod0 = model_io.load_production()
    cfg = {"review_threshold": round(prod0["review_threshold"], 4), "block_threshold": round(prod0["block_threshold"], 4),
           "floor_rules": list(prod0["floor_rules"])}
    good = registry.create_run(conn, analyst, "reference", cfg)
    assert good["gate"]["passed"] is True, good["gate"]
    # Le Lab n'a RIEN changé à la production
    assert {f: (models_tmp / f).read_bytes() for f in before} == before
    assert conn.execute("SELECT version, status FROM model_registry").fetchall() == db_before

    for run, code in ((weak, "GATE_FAILED"), (other, "GATE_FAILED")):
        with pytest.raises(ServiceError) as e:
            registry.promote(conn, analyst, run["id"], "Amina B.", True)
        assert e.value.code == code
    with pytest.raises(ServiceError) as e:
        registry.promote(conn, analyst, good["id"], "Amina B.", False)          # pas de confirmation
    assert e.value.code == "CONFIRMATION_REQUIRED"
    with pytest.raises(ServiceError) as e:
        registry.promote(conn, analyst, good["id"], " ", True)                  # pas de validateur
    assert e.value.code == "APPROVER_REQUIRED"
    for who in (payer, merchant):
        with pytest.raises(ServiceError) as e:
            registry.promote(conn, who, good["id"], "Amina B.", True)
        assert e.value.status == 403

    out = registry.promote(conn, analyst, good["id"], "Amina B.", True)
    prod = model_io.load_production()
    assert prod["version"] == out["version"] and prod["review_threshold"] == cfg["review_threshold"]
    assert prod["floor_rules"] == sorted(cfg["floor_rules"]) and prod["derived_from"] == prod0["version"]
    reg = json.loads((models_tmp / "registry.json").read_text(encoding="utf-8"))
    assert [r["version"] for r in reg if r["status"] == "production"] == [out["version"]]
    row = conn.execute("SELECT approved_by FROM model_registry WHERE status='production'").fetchone()
    assert row["approved_by"] == "Amina B."
    assert conn.execute("SELECT COUNT(*) FROM audit_log WHERE action='LAB_PROMOTION'").fetchone()[0] == 1
    with pytest.raises(ServiceError) as e:
        registry.promote(conn, analyst, good["id"], "Amina B.", True)
    assert e.value.code == "ALREADY_PROMOTED"
    # Retour arrière vers v1 (validation humaine aussi)
    registry.restore(conn, analyst, out["previous"], "Amina B.", True)
    assert model_io.load_production()["version"] == out["previous"]


def test_lab_services_forbid_other_roles(conn, demo):
    from lab import registry
    _, payer, merchant = _users(conn, demo)
    for who in (payer, merchant):
        for fn, args in ((registry.create_run, ("reference",)), (registry.list_runs, ()), (registry.get_run, (1,)),
                         (registry.restore, ("x", "Amina", True))):
            with pytest.raises(ServiceError) as e:
                fn(conn, who, *args)
            assert e.value.status == 403


def test_http_lab_routes(db_path, demo, models_tmp):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    h = {k: {"Authorization": "Bearer " + c.post("/api/demo/login", json={"user_id": demo[v]}).json()["session_token"]}
         for k, v in (("p", "Client habituel"), ("a", "Analyste"))}
    for method, path in (("get", "/api/lab/scenarios"), ("get", "/api/lab/runs"), ("post", "/api/lab/runs"),
                         ("post", "/api/lab/runs/1/promote"), ("post", "/api/lab/restore")):
        kw = {"json": {"scenario": "reference", "approved_by": "x", "version": "x"}} if method == "post" else {}
        assert getattr(c, method)(path, headers=h["p"], **kw).status_code == 403, path
    assert len(c.get("/api/lab/scenarios", headers=h["a"]).json()["scenarios"]) == 7
    bad = c.post("/api/lab/runs", headers=h["a"], json={"scenario": "reference",
                                                         "candidate": {"review_threshold": 0.9, "block_threshold": 0.1}})
    assert bad.status_code == 422
    r = c.post("/api/lab/runs", headers=h["a"], json={"scenario": "mule_discrete"}).json()
    assert r["report"]["systemes"]["production"]["metriques"]["fraudes_signalees"] >= 0 and r["gate"] is None
    lst = c.get("/api/lab/runs", headers=h["a"]).json()
    assert "mule_discrete" in lst["robustesse"]
