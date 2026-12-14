"""Vrai moteur de production : chargement, décisions, raisons en clair, cas difficile."""
from datetime import datetime

import pytest

from app import config
from app.services import analyst_service, demo_service, engine_runtime, payment_service as ps
from engine import model_io
from engine.api import score_transaction
from engine.contract import Decision, Transaction


def _user(conn, uid):
    return dict(conn.execute("SELECT id, role, display_name, home_wilaya FROM users WHERE id=?", (uid,)).fetchone())


def test_production_model_loads_and_is_registered(conn):
    b = model_io.load_production()
    assert b is not None and b["backend"] in ("xgboost", "hgb") and b["synthetic_data"] is True
    assert 0 < b["review_threshold"] <= b["block_threshold"] <= 1
    row = conn.execute("SELECT version, status, approved_by FROM model_registry WHERE status='production'").fetchone()
    assert row["version"] == b["version"] and row["approved_by"]


def test_score_without_state_is_valid():
    tx = Transaction(transaction_id="x", timestamp=datetime(2026, 12, 14, 12), payer_id="p", merchant_id="m",
                     amount_centimes=150_000, qr_type="dynamic", qr_age_s=12)
    r = score_transaction(tx, None)
    assert 0 <= r.score <= 1 and r.model_version.startswith("qrs-") and r.explanation.summary


def _live_tx(conn, payer, merchant_id, amount_centimes, device, benef=None):
    m = conn.execute("SELECT * FROM merchants WHERE id=?", (merchant_id,)).fetchone()
    now = config.now()
    tx = Transaction(transaction_id="probe", timestamp=now, payer_id=payer, merchant_id=merchant_id,
                     amount_centimes=amount_centimes, qr_type="dynamic", qr_age_s=15, device_id=device,
                     device_os="Android", payer_lat=m["lat"], payer_lon=m["lon"], merchant_lat=m["lat"],
                     merchant_lon=m["lon"], merchant_category=m["category"],
                     qr_beneficiary_id=benef or m["account_id"], merchant_account_id=m["account_id"])
    return tx, engine_runtime.build_state(conn, payer, merchant_id, config.fmt(now), device)


def _usual_device(conn, payer):
    return conn.execute("SELECT device_id FROM payments WHERE payer_user_id=? GROUP BY device_id "
                        "ORDER BY COUNT(*) DESC LIMIT 1", (payer,)).fetchone()[0]


def test_ordinary_payment_authorized(conn, demo):
    p, m = demo["Client habituel"], demo["Commerçant habituel"]
    med = conn.execute("SELECT amount_centimes FROM payments WHERE payer_user_id=? AND merchant_id=? "
                       "ORDER BY amount_centimes LIMIT 1 OFFSET 5", (p, m)).fetchone()[0]
    r = score_transaction(*_live_tx(conn, p, m, med, _usual_device(conn, p)))
    assert r.decision == Decision.AUTHORIZE, r.explanation


def test_beneficiary_mismatch_blocked_with_reason(conn, demo):
    p, m = demo["Client habituel"], demo["Commerçant habituel"]
    r = score_transaction(*_live_tx(conn, p, m, 50_000, _usual_device(conn, p), benef="ACC_PIRATE"))
    assert r.decision == Decision.BLOCK
    assert any(x.code == "RULE_BENEFICIARY_MISMATCH" and "ACC_PIRATE" in x.label for x in r.explanation.reasons)
    assert "pas une fraude confirmée" in r.explanation.summary


def test_hard_case_new_device_burst_is_flagged(conn, demo):
    """CAS DIFFICILE OFFICIEL, vrai flux + vrai moteur : la rafale doit être signalée,
    avec des raisons lisibles, sans mouvement d'argent pour les paiements signalés."""
    payer = _user(conn, demo["Client habituel"])
    bal0 = conn.execute("SELECT balance_centimes FROM wallets WHERE owner_user_id=?", (payer["id"],)).fetchone()[0]
    out = demo_service.run_hard_case(conn, payer)
    res = out["results"]
    flagged = [r for r in res if r["decision"] in ("REVIEW", "BLOCK")]
    assert len(flagged) >= len(res) // 2, [r["decision"] for r in res]
    assert res[-1]["decision"] in ("REVIEW", "BLOCK")
    for r in flagged:
        assert r["status"] in ("HELD_REVIEW", "BLOCKED") and r["reasons"]
        assert all(isinstance(x["label"], str) and len(x["label"]) > 15 for x in r["reasons"])
    settled = sum(r["amount_centimes"] for r in res if r["status"] == "SETTLED")
    bal1 = conn.execute("SELECT balance_centimes FROM wallets WHERE owner_user_id=?", (payer["id"],)).fetchone()[0]
    assert bal1 == bal0 - settled
    n_alerts = conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]
    assert n_alerts == len(flagged)
    # une alerte n'est jamais une fraude confirmée : aucun verdict sans décision humaine
    assert conn.execute("SELECT COUNT(*) FROM analyst_verdicts").fetchone()[0] == 0
    q = analyst_service.review_queue(conn, _user(conn, demo["Analyste"]))
    assert {a["payment_id"] for a in q} == {r["payment_id"] for r in flagged}


def test_http_hard_case_and_score_with_real_engine(db_path, demo):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    tok = c.post("/api/demo/login", json={"user_id": demo["Client habituel"]}).json()["session_token"]
    r = c.post("/api/demo/hard-case", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    decisions = [x["decision"] for x in r.json()["results"]]
    assert decisions[-1] in ("REVIEW", "BLOCK") and decisions.count("AUTHORIZE") <= 2
    s = c.post("/score", json={"transaction_id": "t", "timestamp": "2026-12-14T10:00:00+01:00", "payer_id": "p",
                               "merchant_id": "m", "amount_centimes": 100_000, "qr_type": "dynamic",
                               "qr_beneficiary_id": "ACC_X", "merchant_account_id": "ACC_m"})
    assert s.status_code == 200 and s.json()["decision"] == "BLOCK"
