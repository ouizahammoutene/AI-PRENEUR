"""Investigation Center : timeline (uniquement des événements enregistrés) et graphe de relations (arêtes
issues de jointures SQL, ≤ 25 voisins, états vides honnêtes). Un test par endpoint."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def api(db_path):
    return TestClient(app)


def _h(api, uid):
    return {"Authorization": "Bearer " + api.post("/api/demo/login", json={"user_id": uid}).json()["session_token"]}


def _pay(api, conn, demo, amount, payer="Client habituel"):
    hm, hp = _h(api, demo["Commerçant habituel"]), _h(api, demo[payer])
    dev = conn.execute("SELECT device_id FROM payments WHERE payer_user_id=? GROUP BY device_id ORDER BY COUNT(*) DESC LIMIT 1",
                       (demo[payer],)).fetchone()[0]
    req = api.post("/api/merchant/payment-requests", json={"amount_centimes": amount}, headers=hm).json()
    api.get(f"/api/pay/{req['token']}", headers=hp)
    return api.post(f"/api/pay/{req['token']}/confirm", headers=hp,
                    json={"idempotency_key": str(uuid.uuid4()), "device_id": dev, "device_os": "Android"}).json()


def test_timeline_live_review_with_verdict(api, conn, demo):
    ha = _h(api, demo["Analyste"])
    p = _pay(api, conn, demo, 6_000_000)
    alert = conn.execute("SELECT id FROM alerts WHERE payment_id=?", (p["payment_id"],)).fetchone()[0]
    api.post(f"/api/analyst/alerts/{alert}/verdict", json={"verdict": "LEGITIMATE", "comment": "client joint"}, headers=ha)
    t = api.get(f"/api/analyst/payments/{p['payment_id']}/timeline", headers=ha).json()
    assert [s["etape"] for s in t["steps"]] == ["initiation", "analyse", "decision", "humain"]
    labels = {s["etape"]: " | ".join(e["label"] for e in s["evenements"]) for s in t["steps"]}
    assert "Demande de paiement créée" in labels["initiation"] and "QR consulté" in labels["initiation"]
    assert "probabilité brute" in labels["analyse"] and "AMOUNT_EXTREME" in labels["analyse"]
    assert "Décision REVIEW" in labels["decision"] and "Alerte #" in labels["decision"]
    assert "Verdict LEGITIMATE par" in labels["humain"] and "client joint" in labels["humain"]
    assert all(e["source"] for s in t["steps"] for e in s["evenements"])               # chaque événement cite sa source


def test_timeline_history_and_missing_events_are_explicit(api, conn, demo):
    ha = _h(api, demo["Analyste"])
    seed = conn.execute("SELECT id FROM payments WHERE source='seed_csv' LIMIT 1").fetchone()[0]
    t = api.get(f"/api/analyst/payments/{seed}/timeline", headers=ha).json()
    flat = [e for s in t["steps"] for e in s["evenements"]]
    assert any("Historique synthétique" in e["label"] and not e["enregistre"] for e in flat)
    assert any("Non scoré" in e["label"] for e in flat)
    p = _pay(api, conn, demo, 500_000, payer="Client solde faible")                   # REJECTED_FUNDS
    t = api.get(f"/api/analyst/payments/{p['payment_id']}/timeline", headers=ha).json()
    assert any("solde insuffisant" in e["label"] for s in t["steps"] for e in s["evenements"])
    assert api.get("/api/analyst/payments/NOPE/timeline", headers=ha).status_code == 404


def test_graph_payer_has_honest_empty_state_and_limit(api, conn, demo):
    ha = _h(api, demo["Analyste"])
    g = api.get("/api/analyst/graph", params={"type": "payer", "id": demo["Client habituel"]}, headers=ha).json()
    assert g["voisins_affiches"] <= 25 and len(g["nodes"]) - 1 == g["voisins_affiches"]
    assert any("Aucun appareil partagé" in n for n in g["notes"])
    assert all(e["sql"] and e["type"] for e in g["edges"])
    assert "pas une preuve de fraude" in g["avertissement"]
    ids = {n["id"] for n in g["nodes"]}
    assert all(e["source"] in ids and e["target"] in ids for e in g["edges"])
    m = api.get("/api/analyst/graph", params={"type": "merchant", "id": demo["Commerçant habituel"], "limit": 10}, headers=ha).json()
    assert m["voisins_affiches"] <= 10 and m["tronque"] is True and any(e["type"] == "has_account" for e in m["edges"])
    assert api.get("/api/analyst/graph", params={"type": "x", "id": "y"}, headers=ha).status_code == 422
    assert api.get("/api/analyst/graph", params={"type": "payer", "id": "y"}, headers=_h(api, demo["Client habituel"])).status_code == 403


def test_graph_payment_links_other_alerts_and_mismatch_account(api, conn, demo):
    ha = _h(api, demo["Analyste"])
    api.post("/api/demo/hard-case", json={}, headers=_h(api, demo["Client habituel"]))
    pid = conn.execute("SELECT p.id FROM alerts a JOIN payments p ON p.id=a.payment_id ORDER BY a.id DESC LIMIT 1").fetchone()[0]
    g = api.get("/api/analyst/graph", params={"type": "payment", "id": pid}, headers=ha).json()
    assert any(e["type"] == "shares_entity" for e in g["edges"])
    acc = conn.execute("SELECT p.beneficiary_account_id FROM payments p JOIN merchants m ON m.id=p.merchant_id "
                       "WHERE p.beneficiary_account_id<>m.account_id LIMIT 1").fetchone()[0]
    ga = api.get("/api/analyst/graph", params={"type": "account", "id": acc}, headers=ha).json()
    assert any(e["type"] == "qr_other_account" for e in ga["edges"])


def test_entity_search(api, demo):
    ha = _h(api, demo["Analyste"])
    r = api.get("/api/analyst/entities", params={"q": demo["Commerçant habituel"]}, headers=ha).json()
    assert {"type": "merchant", "ref": demo["Commerçant habituel"]}.items() <= r[0].items()
    assert api.get("/api/analyst/entities", params={"q": "x"}, headers=ha).json() == []
