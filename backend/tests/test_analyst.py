"""Parcours analyste : file, transactions, détail, verdicts, rapports séparés, audit, rôles."""
import uuid

import pytest

from app.errors import ServiceError
from app.services import analyst_service as an, payment_service as ps

pytestmark = pytest.mark.usefixtures("stub_engine")   # décisions déterministes (cf. conftest)


def _user(conn, uid):
    return dict(conn.execute("SELECT id, role, display_name, home_wilaya FROM users WHERE id=?", (uid,)).fetchone())


@pytest.fixture
def setup(conn, demo):
    u = {k: _user(conn, demo[v]) for k, v in (("payer", "Client habituel"), ("merchant", "Commerçant habituel"),
                                              ("analyst", "Analyste"))}

    def pay(amount_dzd):
        req = ps.create_payment_request(conn, u["merchant"], amount_dzd * 100)
        return ps.confirm_payment(conn, u["payer"], req["token"], str(uuid.uuid4()))
    return u, pay


def _bal(conn, uid):
    return conn.execute("SELECT balance_centimes FROM wallets WHERE owner_user_id=?", (uid,)).fetchone()[0]


def test_queue_detail_verdict_and_reports(conn, setup):
    u, pay = setup
    ok = pay(1_000)
    rv1, rv2, bl = pay(25_000), pay(30_000), pay(150_000)
    q = an.review_queue(conn, u["analyst"])
    assert [a["decision"] for a in q] == ["REVIEW", "REVIEW", "BLOCK"]       # REVIEW d'abord
    assert q[0]["score"] >= q[1]["score"]                                     # puis par score
    assert {a["payment_id"] for a in q} == {rv1["payment_id"], rv2["payment_id"], bl["payment_id"]}
    assert all(a["reasons"] for a in q)
    det = an.payment_detail(conn, u["analyst"], rv1["payment_id"])
    assert det["alert"]["status"] == "OPEN" and det["reasons"] and det["ledger"] == []
    assert det["payer_context"]["n"] > 100 and "idempotency_key" not in det
    bal_p, bal_m = _bal(conn, u["payer"]["id"]), _bal(conn, u["merchant"]["id"])

    alert = {a["payment_id"]: a["alert_id"] for a in q}
    an.record_verdict(conn, u["analyst"], alert[rv1["payment_id"]], "LEGITIMATE", "client joint")
    an.record_verdict(conn, u["analyst"], alert[bl["payment_id"]], "CONFIRMED_FRAUD")
    an.record_verdict(conn, u["analyst"], alert[rv2["payment_id"]], "TRANSFERRED", "équipe conformité")
    # un verdict ne déplace jamais d'argent
    assert (_bal(conn, u["payer"]["id"]), _bal(conn, u["merchant"]["id"])) == (bal_p, bal_m)
    assert an.review_queue(conn, u["analyst"]) == []

    r = an.reports(conn, u["analyst"])
    h = r["humain"]
    assert r["alertes_total"] == 3
    assert h["fraudes_confirmees"]["total"] == 1 and h["fraudes_confirmees"]["BLOCK"] == 1
    assert h["fausses_alertes"]["total"] == 1 and h["fausses_alertes"]["REVIEW"] == 1
    assert h["en_attente"]["total"] == 1                     # TRANSFERRED reste en attente
    assert r["simule"]["fraudes_confirmees"]["total"] == 0
    assert "jamais une fraude confirmée" in r["definitions"]["regle"]
    assert r["evaluation_hors_ligne"]["source"].startswith("Étiquettes synthétiques")

    # déjà qualifiée -> 409 ; transférée -> peut encore être qualifiée
    with pytest.raises(ServiceError) as e:
        an.record_verdict(conn, u["analyst"], alert[bl["payment_id"]], "LEGITIMATE")
    assert e.value.status == 409
    an.record_verdict(conn, u["analyst"], alert[rv2["payment_id"]], "CONFIRMED_FRAUD")
    assert an.reports(conn, u["analyst"])["humain"]["fraudes_confirmees"]["total"] == 2
    acts = [x["action"] for x in an.audit_log(conn, u["analyst"], "ANALYST_VERDICT")]
    assert len(acts) == 4


def test_simulated_verdicts_counted_separately(conn, setup):
    u, pay = setup
    rv = pay(25_000)
    a = an.review_queue(conn, u["analyst"])[0]
    an.record_verdict(conn, u["analyst"], a["alert_id"], "CONFIRMED_FRAUD", "simulé", simulated=True)
    r = an.reports(conn, u["analyst"])
    assert r["simule"]["fraudes_confirmees"]["total"] == 1
    assert r["humain"]["fraudes_confirmees"]["total"] == 0
    assert an.payment_detail(conn, u["analyst"], rv["payment_id"])["verdicts"][0]["simulated"] == 1


def test_transactions_filters(conn, setup):
    u, pay = setup
    pay(1_000); pay(25_000); pay(150_000)
    allp = an.list_transactions(conn, u["analyst"])
    assert allp["total"] == 3
    assert an.list_transactions(conn, u["analyst"], decision="BLOCK")["total"] == 1
    assert an.list_transactions(conn, u["analyst"], status="HELD_REVIEW")["items"][0]["alert_status"] == "OPEN"
    assert an.list_transactions(conn, u["analyst"], source="seed_csv", limit=5)["total"] > 100_000
    with pytest.raises(ServiceError):
        an.list_transactions(conn, u["analyst"], decision="DROP TABLE")


def test_bad_verdict_and_unknown_alert(conn, setup):
    u, pay = setup
    pay(25_000)
    a = an.review_queue(conn, u["analyst"])[0]
    with pytest.raises(ServiceError) as e:
        an.record_verdict(conn, u["analyst"], a["alert_id"], "FRAUDE")
    assert e.value.status == 422
    with pytest.raises(ServiceError) as e:
        an.record_verdict(conn, u["analyst"], 99999, "LEGITIMATE")
    assert e.value.status == 404


@pytest.mark.parametrize("fn,args", [
    (an.review_queue, ()), (an.list_transactions, ()), (an.payment_detail, ("x",)),
    (an.record_verdict, (1, "LEGITIMATE")), (an.reports, ()), (an.audit_log, ()), (an.model_metrics, ()),
])
def test_all_analyst_services_forbid_other_roles(conn, setup, fn, args):
    u, _ = setup
    for who in ("payer", "merchant"):
        with pytest.raises(ServiceError) as e:
            fn(conn, u[who], *args)
        assert e.value.status == 403


def test_http_analyst_routes_403_and_flow(db_path, demo):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    h = {k: {"Authorization": "Bearer " + c.post("/api/demo/login", json={"user_id": demo[v]}).json()["session_token"]}
         for k, v in (("p", "Client habituel"), ("m", "Commerçant habituel"), ("a", "Analyste"))}
    routes = [("get", "/api/analyst/queue"), ("get", "/api/analyst/transactions"), ("get", "/api/analyst/payments/x"),
              ("post", "/api/analyst/alerts/1/verdict"), ("get", "/api/analyst/reports"), ("get", "/api/analyst/audit"),
              ("get", "/api/metrics/model")]
    for method, path in routes:
        kw = {"json": {"verdict": "LEGITIMATE"}} if method == "post" else {}
        assert getattr(c, method)(path, **kw).status_code == 401, path
        for who in ("p", "m"):
            assert getattr(c, method)(path, headers=h[who], **kw).status_code == 403, (path, who)
    req = c.post("/api/merchant/payment-requests", json={"amount_centimes": 2_500_000}, headers=h["m"]).json()
    r = c.post(f"/api/pay/{req['token']}/confirm", json={"idempotency_key": str(uuid.uuid4())}, headers=h["p"]).json()
    q = c.get("/api/analyst/queue", headers=h["a"]).json()
    alert_id = [a for a in q if a["payment_id"] == r["payment_id"]][0]["alert_id"]
    v = c.post(f"/api/analyst/alerts/{alert_id}/verdict", json={"verdict": "LEGITIMATE", "comment": "ok"}, headers=h["a"])
    assert v.status_code == 200 and "Aucun solde" in v.json()["note"]
    rep = c.get("/api/analyst/reports", headers=h["a"]).json()
    assert rep["humain"]["fausses_alertes"]["total"] == 1
    m = c.get("/api/metrics/model", headers=h["a"]).json()
    assert m["metrics"]["production_system"] and m["registry"][0]["status"] == "production"
    d = c.get(f"/api/analyst/payments/{r['payment_id']}", headers=h["a"]).json()
    assert d["verdicts"][0]["verdict"] == "LEGITIMATE"
    me = c.get("/api/me", headers=h["p"]).json()
    assert me["usual_device"]["device_id"] and me["last_location"]["lat"]
