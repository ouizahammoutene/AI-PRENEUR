"""Etape 0. Lancer depuis backend/ : python -m pytest tests/test_api_smoke.py -q"""
import pytest

pytest.importorskip("fastapi", reason="FastAPI non installé : test HTTP à lancer sur la machine de dev")
pytest.importorskip("httpx", reason="httpx requis par TestClient")
from fastapi.testclient import TestClient  # noqa: E402


# Tests de MÉCANIQUE (sécurité du paiement / API) : moteur factice imposé, cf. conftest.stub_engine
pytestmark = pytest.mark.usefixtures("stub_engine")

from app.main import app  # noqa: E402

client = TestClient(app)


def _tx(amount=100_000, **over):  # centimes (1 000 DZD)
    d = {
        "transaction_id": "t1",
        "timestamp": "2026-09-01T10:00:00",
        "payer_id": "p1",
        "merchant_id": "m1",
        "amount_centimes": amount,
        "qr_type": "dynamic",
    }
    d.update(over)
    return d


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


@pytest.mark.parametrize("amount,decision", [
    (100_000, "AUTHORIZE"),      # 1 000 DZD
    (2_500_000, "REVIEW"),       # 25 000 DZD
    (15_000_000, "BLOCK"),       # 150 000 DZD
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
    assert client.post("/score", json=_tx(100_000, qr_type="magic")).status_code == 422
    assert client.post("/score", json=_tx(1000.5)).status_code == 422  # pas de float
