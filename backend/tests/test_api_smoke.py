"""Etape 0. Lancer depuis backend/ : python -m pytest tests/test_api_smoke.py -q"""
import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _tx(amount=1000, **over):
    d = {
        "transaction_id": "t1",
        "timestamp": "2026-09-01T10:00:00",
        "payer_id": "p1",
        "merchant_id": "m1",
        "amount_dzd": amount,
        "qr_type": "dynamic",
    }
    d.update(over)
    return d


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


@pytest.mark.parametrize("amount,decision", [
    (1000, "AUTHORIZE"),
    (25_000, "REVIEW"),
    (150_000, "BLOCK"),
])
def test_three_decisions(amount, decision):
    r = client.post("/score", json=_tx(amount))
    assert r.status_code == 200
    assert r.json()["decision"] == decision


def test_response_fields():
    body = client.post("/score", json=_tx()).json()
    for k in ("transaction_id", "score", "decision", "explanation",
              "model_version", "review_threshold", "block_threshold"):
        assert k in body
    assert 0 <= body["score"] <= 1


def test_rejects_non_positive_amount_and_unknown_qr_type():
    assert client.post("/score", json=_tx(0)).status_code == 422
    assert client.post("/score", json=_tx(1000, qr_type="magic")).status_code == 422
