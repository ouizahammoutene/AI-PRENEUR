"""Security Operations Center : un test par endpoint. Live, historique synthétique et simulations restent
séparés ; une simulation n'entre dans aucun indicateur live. DONNÉES SYNTHÉTIQUES."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def api(db_path):
    return TestClient(app)


def _h(api, uid):
    return {"Authorization": "Bearer " + api.post("/api/demo/login", json={"user_id": uid}).json()["session_token"]}


def _pay(api, conn, demo, amount):
    hm, hp = _h(api, demo["Commerçant habituel"]), _h(api, demo["Client habituel"])
    dev = conn.execute("SELECT device_id FROM payments WHERE payer_user_id=? GROUP BY device_id ORDER BY COUNT(*) DESC LIMIT 1",
                       (demo["Client habituel"],)).fetchone()[0]
    req = api.post("/api/merchant/payment-requests", json={"amount_centimes": amount}, headers=hm).json()
    return api.post(f"/api/pay/{req['token']}/confirm", headers=hp,
                    json={"idempotency_key": str(uuid.uuid4()), "device_id": dev, "device_os": "Android"}).json()


def test_overview_separates_live_history_and_simulations(api, conn, demo):
    ha = _h(api, demo["Analyste"])
    assert api.get("/api/soc/overview", headers=_h(api, demo["Client habituel"])).status_code == 403
    _pay(api, conn, demo, 185_000)
    _pay(api, conn, demo, 6_000_000)
    api.post("/api/demo/simulations/qr-altere", headers=_h(api, demo["Client habituel"]))
    o = api.get("/api/soc/overview", headers=ha).json()
    assert o["live"]["volume"] == 2 and o["live"]["AUTHORIZE"] == 1 and o["live"]["REVIEW"] == 1 and o["live"]["BLOCK"] == 0
    assert o["historique_synthetique"]["volume"] == 113_217
    assert o["simulations"]["nombre"] == 1 and o["alertes_live"]["ouvertes"] == 1   # la simulation (BLOCK) n'est pas comptée
    assert api.get("/api/soc/overview?periode=1h", headers=ha).json()["historique_synthetique"]["volume"] == 0
    assert api.get("/api/soc/overview?periode=xx", headers=ha).status_code == 422


def test_feed_polling_with_cursor_and_simulation_badge(api, conn, demo):
    ha = _h(api, demo["Analyste"])
    f0 = api.get("/api/soc/feed", headers=ha).json()
    assert "pas du streaming" in f0["mode"]
    assert {x["kind"] for x in f0["items"]} == {"historique"}                        # base neuve : rien de live
    p = _pay(api, conn, demo, 185_000)
    api.post("/api/demo/simulations/qr-altere", headers=_h(api, demo["Client habituel"]))
    f1 = api.get("/api/soc/feed", params={"since": f0["cursor"]} if f0["cursor"] else {}, headers=ha).json()
    kinds = {x["kind"]: x for x in f1["items"]}
    assert kinds["live"]["id"] == p["payment_id"] and kinds["simulation"]["decision"] == "BLOCK"
    f2 = api.get("/api/soc/feed", params={"since": f1["cursor"]}, headers=ha).json()
    assert f2["items"] == [] and f2["cursor"] == f1["cursor"]                        # rien de nouveau
    assert api.get("/api/soc/feed", params={"since": "pas-une-date"}, headers=ha).status_code == 422


def test_priority_alerts_sorted_by_severity_score_recency(api, conn, demo):
    ha = _h(api, demo["Analyste"])
    _pay(api, conn, demo, 6_000_000)                                                  # REVIEW
    api.post("/api/demo/hard-case", json={}, headers=_h(api, demo["Client habituel"]))  # BLOCK
    rows = api.get("/api/soc/alerts", headers=ha).json()
    sev = [0 if r["decision"] == "BLOCK" else 1 for r in rows]
    assert sev == sorted(sev) and rows[-1]["decision"] == "REVIEW"
    blocks = [r["score"] for r in rows if r["decision"] == "BLOCK"]
    assert blocks == sorted(blocks, reverse=True)
    assert all(r["decision"] == "REVIEW" for r in api.get("/api/soc/alerts?niveau=REVIEW", headers=ha).json())
    assert api.get("/api/soc/alerts?statut=CLOSED", headers=ha).json() == []
    assert api.get("/api/soc/alerts?niveau=X", headers=ha).status_code == 422


def test_analytics_series_answer_questions(api, conn, demo):
    ha = _h(api, demo["Analyste"])
    _pay(api, conn, demo, 6_000_000)
    a = api.get("/api/soc/analytics", headers=ha).json()
    assert all("question" in v for v in a.values())
    assert sum(s["REVIEW"] for s in a["live_decisions_par_heure"]["series"]) == 1
    assert {"code": "RULE_AMOUNT_EXTREME", "alertes": 1} in a["live_regles_sur_alertes"]["series"]
    assert sum(s["paiements"] for s in a["historique_par_jour"]["series"]) == 113_217
    assert sum(s["paiements"] for s in a["historique_montants"]["series"]) == 113_217
