"""Tests HTTP du flux de paiement (FastAPI TestClient).
NON EXECUTES dans l'environnement de developpement de l'assistant (FastAPI absent) :
ils sont ignores (skip) la-bas et doivent etre lances sur Windows."""
from __future__ import annotations

import uuid

import pytest

pytest.importorskip("fastapi", reason="FastAPI non installé : test HTTP à lancer sur la machine de dev")
pytest.importorskip("httpx", reason="httpx requis par TestClient")
from fastapi.testclient import TestClient  # noqa: E402


# Tests de MÉCANIQUE (sécurité du paiement / API) : moteur factice imposé, cf. conftest.stub_engine
pytestmark = pytest.mark.usefixtures("stub_engine")


@pytest.fixture
def client(db_path):
    from app.main import app
    return TestClient(app)


def _login(client, user_id):
    r = client.post("/api/demo/login", json={"user_id": user_id})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['session_token']}"}


def _create(client, h, amount_centimes):
    r = client.post("/api/merchant/payment-requests", json={"amount_centimes": amount_centimes}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_full_flow_authorize_and_replay(client, demo):
    hm, hp = _login(client, demo["Commerçant habituel"]), _login(client, demo["Client habituel"])
    accounts = client.get("/api/demo/accounts").json()
    assert {a["user_id"] for a in accounts} >= {demo["Client habituel"], demo["Analyste"]}
    before = client.get("/api/me", headers=hp).json()["wallet"]["balance_centimes"]
    req = _create(client, hm, 185_000)
    assert req["pay_url"].endswith("/pay/" + req["token"])
    view = client.get(f"/api/pay/{req['token']}", headers=hp).json()
    assert view["amount_centimes"] == 185_000 and view["status"] == "PENDING"
    body = {"idempotency_key": str(uuid.uuid4()), "device_id": "D-HTTP", "device_os": "Android",
            "amount_centimes": 1, "merchant_id": "M00001"}          # champs forges : ignores
    r = client.post(f"/api/pay/{req['token']}/confirm", json=body, headers=hp)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "SETTLED" and r.json()["amount_centimes"] == 185_000
    assert client.get("/api/me", headers=hp).json()["wallet"]["balance_centimes"] == before - 185_000
    again = client.post(f"/api/pay/{req['token']}/confirm", json=body, headers=hp)       # meme cle
    assert again.status_code == 200 and again.json()["payment_id"] == r.json()["payment_id"]
    body2 = dict(body, idempotency_key=str(uuid.uuid4()))
    replay = client.post(f"/api/pay/{req['token']}/confirm", json=body2, headers=hp)     # autre cle
    assert replay.status_code == 409 and replay.json()["code"] == "TOKEN_ALREADY_USED"
    st = client.get(f"/api/merchant/payment-requests/{req['token']}", headers=hm).json()
    assert st["status"] == "USED" and st["payment"]["status"] == "SETTLED"
    hist = client.get("/api/wallet/history", headers=hp).json()
    assert hist["entries"][0]["delta_centimes"] == -185_000


def test_float_amount_rejected(client, demo):
    hm = _login(client, demo["Commerçant habituel"])
    r = client.post("/api/merchant/payment-requests", json={"amount_centimes": 1000.5}, headers=hm)
    assert r.status_code == 422


def test_roles_http(client, demo):
    hp, hm, ha = (_login(client, demo[k]) for k in ("Client habituel", "Commerçant habituel", "Analyste"))
    assert client.get("/api/analyst/queue").status_code == 401
    assert client.get("/api/analyst/queue", headers=hp).status_code == 403
    assert client.get("/api/analyst/queue", headers=hm).status_code == 403
    assert client.get("/api/analyst/queue", headers=ha).status_code == 200
    assert client.post("/api/merchant/payment-requests", json={"amount_centimes": 100}, headers=hp).status_code == 403
    req = _create(client, hm, 10_000)
    r = client.post(f"/api/pay/{req['token']}/confirm", json={"idempotency_key": str(uuid.uuid4())}, headers=hm)
    assert r.status_code == 403


def test_review_visible_in_queue_and_hard_case(client, demo):
    hp, hm, ha = (_login(client, demo[k]) for k in ("Client habituel", "Commerçant habituel", "Analyste"))
    req = _create(client, hm, 2_500_000)
    r = client.post(f"/api/pay/{req['token']}/confirm", json={"idempotency_key": str(uuid.uuid4())}, headers=hp)
    assert r.json()["status"] == "HELD_REVIEW"
    q = client.get("/api/analyst/queue", headers=ha).json()
    assert r.json()["payment_id"] in {a["payment_id"] for a in q}
    hc = client.post("/api/demo/hard-case", headers=hp)
    assert hc.status_code == 200 and len(hc.json()["results"]) >= 5
