"""Phase 1 (v1.1 UI) : décomposition du score, colonnes additives, audit du refus pour solde insuffisant,
simulation « QR dynamique altéré ». DONNÉES SYNTHÉTIQUES ; une alerte n'est jamais une fraude confirmée."""
import json
import uuid

import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.main import app


@pytest.fixture
def api(db_path):
    return TestClient(app)


def _h(api, uid):
    return {"Authorization": "Bearer " + api.post("/api/demo/login", json={"user_id": uid}).json()["session_token"]}


def _usual_device(conn, uid):
    return conn.execute("SELECT device_id FROM payments WHERE payer_user_id=? GROUP BY device_id "
                        "ORDER BY COUNT(*) DESC LIMIT 1", (uid,)).fetchone()[0]


def _pay(api, conn, demo, payer_label, amount_centimes):
    hm, hp = _h(api, demo["Commerçant habituel"]), _h(api, demo[payer_label])
    req = api.post("/api/merchant/payment-requests", json={"amount_centimes": amount_centimes}, headers=hm).json()
    r = api.post(f"/api/pay/{req['token']}/confirm", headers=hp,
                 json={"idempotency_key": str(uuid.uuid4()), "device_id": _usual_device(conn, demo[payer_label]),
                       "device_os": "Android"})
    assert r.status_code == 200, r.text
    return r.json()


def test_live_payment_stores_score_breakdown(api, conn, demo):
    body = _pay(api, conn, demo, "Client habituel", 6_000_000)          # 60 000 DZD -> REVIEW (règle de politique)
    row = conn.execute("SELECT score, decision, model_proba, rule_floor, features_json FROM payments WHERE id=?",
                       (body["payment_id"],)).fetchone()
    fl = json.loads(row["rule_floor"])
    assert row["decision"] == "REVIEW" and fl["garde_fous"] == ["AMOUNT_EXTREME"]
    assert row["model_proba"] is not None and 0 <= row["model_proba"] <= 1
    # le score affiché reste max(probabilité, plancher) : rien n'est changé dans la décision ni le score
    assert row["score"] == pytest.approx(max(row["model_proba"], fl["review_threshold"]))
    assert len(json.loads(row["features_json"])) > 10
    ha = _h(api, demo["Analyste"])
    sb = api.get(f"/api/analyst/payments/{body['payment_id']}", headers=ha).json()["score_breakdown"]
    assert sb["enregistre"] is True and sb["garde_fous_plancher"] == ["AMOUNT_EXTREME"]
    assert sb["seuil_review"] == pytest.approx(0.2314, abs=1e-4) and sb["seuil_block"] == pytest.approx(0.27)
    assert sb["probabilite_modele"] < sb["seuil_review"] <= sb["score_affiche"]     # le plancher vient de la règle


def test_old_rows_read_as_not_recorded(api, conn, demo):
    ha = _h(api, demo["Analyste"])
    seed_id = conn.execute("SELECT id FROM payments WHERE source='seed_csv' LIMIT 1").fetchone()[0]
    assert api.get(f"/api/analyst/payments/{seed_id}", headers=ha).json()["score_breakdown"] is None
    body = _pay(api, conn, demo, "Client habituel", 185_000)
    conn.execute("UPDATE payments SET model_proba=NULL, rule_floor=NULL, features_json=NULL WHERE id=?",
                 (body["payment_id"],))          # paiement « d'avant la v1.1 »
    sb = api.get(f"/api/analyst/payments/{body['payment_id']}", headers=ha).json()["score_breakdown"]
    assert sb["enregistre"] is False and sb["probabilite_modele"] is None and sb["score_affiche"] is not None


def test_migration_is_additive(tmp_path):
    p = tmp_path / "old.db"
    c = db.connect(p)
    db.init_schema(c)
    for col in ("model_proba", "rule_floor", "features_json"):
        c.execute(f"ALTER TABLE payments DROP COLUMN {col}")      # base « ancienne »
    c.execute("DROP INDEX ix_payments_created")
    c.execute("INSERT INTO users VALUES ('P1','payer','x',NULL,'2026-01-01')")
    c.execute("INSERT INTO users VALUES ('U1','merchant','m',NULL,'2026-01-01')")
    c.execute("INSERT INTO merchants VALUES ('M1','U1','m','food',NULL,NULL,NULL,'ACC_M1')")
    c.execute("INSERT INTO payments (id, payer_user_id, merchant_id, amount_centimes, created_at, status, source) "
              "VALUES ('X','P1','M1',100,'2026-01-01T00:00:00.000+01:00','SETTLED','seed_csv')")
    c.close()
    db._MIGRATED.discard(str(p))
    c = db.connect(p)
    cols = {r[1] for r in c.execute("PRAGMA table_info(payments)")}
    assert {"model_proba", "rule_floor", "features_json"} <= cols
    assert c.execute("SELECT id, model_proba FROM payments").fetchall()[0][:] == ("X", None)
    assert c.execute("SELECT name FROM sqlite_master WHERE name='ix_payments_created'").fetchone()


def test_insufficient_funds_has_dedicated_audit(api, conn, demo):
    uid = demo["Client solde faible"]
    before = conn.execute("SELECT balance_centimes FROM wallets WHERE owner_user_id=?", (uid,)).fetchone()[0]
    body = _pay(api, conn, demo, "Client solde faible", 185_000)        # 1 850 DZD > 500 DZD
    assert body["status"] == "REJECTED_FUNDS"
    a = conn.execute("SELECT details_json FROM audit_log WHERE action='PAYMENT_REJECTED_FUNDS' AND entity_id=?",
                     (body["payment_id"],)).fetchone()
    assert a is not None and json.loads(a[0])["amount_centimes"] == 185_000
    assert conn.execute("SELECT balance_centimes FROM wallets WHERE owner_user_id=?", (uid,)).fetchone()[0] == before


def test_altered_qr_simulation(api, conn, demo, monkeypatch):
    count = lambda t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]  # noqa: E731
    before = {t: count(t) for t in ("payments", "alerts", "ledger_entries", "devices", "payment_requests")}
    assert api.post("/api/demo/simulations/qr-altere").status_code == 401          # sans session
    assert api.post("/api/demo/simulations/qr-altere", headers=_h(api, demo["Commerçant habituel"])).status_code == 403
    r = api.post("/api/demo/simulations/qr-altere", headers=_h(api, demo["Client habituel"]))
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["simulation"] == "qr_dynamique_altere" and d["enregistre_dans_les_statistiques"] is False
    assert d["compte_beneficiaire_qr"] != d["compte_commercant"]
    assert d["decision"] == "BLOCK" and "BENEFICIARY_MISMATCH" in d["garde_fous_plancher"]
    assert {t: count(t) for t in before} == before          # aucune écriture de paiement : hors statistiques live
    assert conn.execute("SELECT COUNT(*) FROM audit_log WHERE action='DEMO_SIMULATION' AND entity_type='simulation'"
                        ).fetchone()[0] == 1
    monkeypatch.setattr(config, "DEMO_SIMULATIONS", False)
    r = api.post("/api/demo/simulations/qr-altere", headers=_h(api, demo["Client habituel"]))
    assert r.status_code == 403 and r.json()["code"] == "SIMULATIONS_DISABLED"
