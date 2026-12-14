"""Tests de securite du paiement (CONTRAT.md §4), au niveau service, sur une vraie base
SQLite seedee depuis les CSV. Moteur FACTICE : < 20 000 DZD AUTHORIZE,
>= 20 000 DZD REVIEW, >= 100 000 DZD BLOCK."""
from __future__ import annotations

import threading
import uuid
from datetime import timedelta

import pytest

from app import config, db
from app.errors import ServiceError
from app.services import analyst_service, auth_service, demo_service, engine_runtime, payment_service as ps

# Tests de MÉCANIQUE (sécurité du paiement / API) : moteur factice imposé, cf. conftest.stub_engine
pytestmark = pytest.mark.usefixtures("stub_engine")


DZD = 100


def _user(conn, uid):
    return dict(conn.execute("SELECT id, role, display_name, home_wilaya FROM users WHERE id=?", (uid,)).fetchone())


def _bal(conn, uid):
    return conn.execute("SELECT balance_centimes FROM wallets WHERE owner_user_id=?", (uid,)).fetchone()[0]


def _key():
    return str(uuid.uuid4())


@pytest.fixture
def actors(conn, demo):
    return {"payer": _user(conn, demo["Client habituel"]), "low": _user(conn, demo["Client solde faible"]),
            "merchant": _user(conn, demo["Commerçant habituel"]), "analyst": _user(conn, demo["Analyste"])}


def _request(conn, actors, amount_dzd, **kw):
    return ps.create_payment_request(conn, actors["merchant"], amount_dzd * DZD, **kw)


def _counts(conn):
    return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("ledger_entries", "alerts")} | {
        "live": conn.execute("SELECT COUNT(*) FROM payments WHERE source='live'").fetchone()[0]}


# 1 ------------------------------------------------------------------ AUTHORIZE
def test_authorize_moves_money_and_ledger_sums_to_zero(conn, actors):
    p, m = actors["payer"]["id"], actors["merchant"]["id"]
    b_p, b_m = _bal(conn, p), _bal(conn, m)
    req = _request(conn, actors, 1_850)
    res = ps.confirm_payment(conn, actors["payer"], req["token"], _key(), {"device_id": "D-TEST", "device_os": "Android"})
    assert res["decision"] == "AUTHORIZE" and res["status"] == "SETTLED"
    assert _bal(conn, p) == b_p - 1_850 * DZD
    assert _bal(conn, m) == b_m + 1_850 * DZD
    assert res["payer_balance_centimes"] == _bal(conn, p)
    rows = conn.execute("SELECT delta_centimes FROM ledger_entries WHERE payment_id=?", (res["payment_id"],)).fetchall()
    assert len(rows) == 2 and sum(r[0] for r in rows) == 0
    assert conn.execute("SELECT SUM(delta_centimes) FROM ledger_entries").fetchone()[0] == 0
    assert conn.execute("SELECT status FROM payment_requests WHERE token=?", (req["token"],)).fetchone()[0] == "USED"
    actions = {r[0] for r in conn.execute("SELECT action FROM audit_log")}
    assert {"PAYMENT_REQUEST_CREATED", "TRANSFER_SETTLED", "PAYMENT_DECIDED"} <= actions


# 2 ------------------------------------------------------------------ REVIEW / BLOCK
@pytest.mark.parametrize("amount_dzd,decision,status", [(25_000, "REVIEW", "HELD_REVIEW"),
                                                        (150_000, "BLOCK", "BLOCKED")])
def test_review_and_block_move_no_balance(conn, actors, amount_dzd, decision, status):
    p, m = actors["payer"]["id"], actors["merchant"]["id"]
    b_p, b_m = _bal(conn, p), _bal(conn, m)
    req = _request(conn, actors, amount_dzd)
    res = ps.confirm_payment(conn, actors["payer"], req["token"], _key())
    assert (res["decision"], res["status"]) == (decision, status)
    assert (_bal(conn, p), _bal(conn, m)) == (b_p, b_m)
    assert conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0] == 0
    alert = conn.execute("SELECT decision, status FROM alerts WHERE payment_id=?", (res["payment_id"],)).fetchone()
    assert tuple(alert) == (decision, "OPEN")
    # visible dans la file analyste
    q = analyst_service.review_queue(conn, actors["analyst"])
    assert [a["payment_id"] for a in q] == [res["payment_id"]]


# 3 ------------------------------------------------------------------ rejeu
def test_token_replay_rejected(conn, actors):
    p = actors["payer"]["id"]
    req = _request(conn, actors, 500)
    ps.confirm_payment(conn, actors["payer"], req["token"], _key())
    b = _bal(conn, p)
    with pytest.raises(ServiceError) as e:
        ps.confirm_payment(conn, actors["payer"], req["token"], _key())
    assert e.value.status == 409 and e.value.code == "TOKEN_ALREADY_USED"
    assert _bal(conn, p) == b
    assert conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0] == 2
    assert conn.execute("SELECT COUNT(*) FROM audit_log WHERE action='REPLAY_REJECTED'").fetchone()[0] == 1


# 4 ------------------------------------------------------------------ expiration
def test_expired_token_rejected(conn, actors):
    t0 = config.now()
    req = _request(conn, actors, 500, now=t0)
    before = _counts(conn)
    later = t0 + timedelta(seconds=config.PAYMENT_REQUEST_TTL_S + 1)
    assert ps.view_payment_request(conn, actors["payer"], req["token"], now=later)["status"] == "EXPIRED"
    with pytest.raises(ServiceError) as e:
        ps.confirm_payment(conn, actors["payer"], req["token"], _key(), now=later)
    assert e.value.status == 410
    assert _counts(conn) == before
    assert conn.execute("SELECT status FROM payment_requests WHERE token=?", (req["token"],)).fetchone()[0] == "EXPIRED"
    # juste avant l'expiration : accepte
    req2 = _request(conn, actors, 500, now=t0)
    ok = ps.confirm_payment(conn, actors["payer"], req2["token"], _key(),
                            now=t0 + timedelta(seconds=config.PAYMENT_REQUEST_TTL_S - 1))
    assert ok["status"] == "SETTLED"


def test_unknown_token_404(conn, actors):
    with pytest.raises(ServiceError) as e:
        ps.confirm_payment(conn, actors["payer"], "inexistant-xyz", _key())
    assert e.value.status == 404


# 5 ------------------------------------------------------------------ montant force
def test_forged_client_fields_ignored(conn, actors):
    p = actors["payer"]["id"]
    b = _bal(conn, p)
    req = _request(conn, actors, 1_200)
    forged = {"amount_centimes": 1, "amount_dzd": 0.01, "merchant_id": "M00001",
              "beneficiary_account_id": "ACC_PIRATE", "qr_age_s": 0, "device_id": "D-X"}
    res = ps.confirm_payment(conn, actors["payer"], req["token"], _key(), signals=forged)
    assert res["amount_centimes"] == 1_200 * DZD
    assert _bal(conn, p) == b - 1_200 * DZD
    row = conn.execute("SELECT merchant_id, beneficiary_account_id, amount_centimes FROM payments WHERE id=?",
                       (res["payment_id"],)).fetchone()
    assert row["merchant_id"] == actors["merchant"]["id"]
    assert row["beneficiary_account_id"] != "ACC_PIRATE"
    assert row["amount_centimes"] == 1_200 * DZD


def test_non_integer_amount_refused(conn, actors):
    for bad in (1000.5, 1000.0, "1000", True, 0, -5):
        with pytest.raises(ServiceError) as e:
            ps.create_payment_request(conn, actors["merchant"], bad)
        assert e.value.status == 422


def test_qr_age_computed_server_side(conn, actors):
    t0 = config.now()
    req = _request(conn, actors, 300, now=t0)
    res = ps.confirm_payment(conn, actors["payer"], req["token"], _key(), {"qr_age_s": 9999},
                             now=t0 + timedelta(seconds=42))
    age = conn.execute("SELECT qr_age_s FROM payments WHERE id=?", (res["payment_id"],)).fetchone()[0]
    assert age == pytest.approx(42.0, abs=0.01)


# 6 ------------------------------------------------------------------ idempotence
def test_same_idempotency_key_same_response(conn, actors):
    p = actors["payer"]["id"]
    req = _request(conn, actors, 700)
    k = _key()
    r1 = ps.confirm_payment(conn, actors["payer"], req["token"], k)
    b = _bal(conn, p)
    r2 = ps.confirm_payment(conn, actors["payer"], req["token"], k)
    assert r2.pop("idempotent_replay") is True and r1.pop("idempotent_replay") is False
    assert r1 == r2
    assert _bal(conn, p) == b
    assert conn.execute("SELECT COUNT(*) FROM payments WHERE source='live'").fetchone()[0] == 1
    # meme cle sur un autre jeton : refus
    other = _request(conn, actors, 700)
    with pytest.raises(ServiceError) as e:
        ps.confirm_payment(conn, actors["payer"], other["token"], k)
    assert e.value.code == "IDEMPOTENCY_KEY_REUSED"


def test_idempotency_unique_constraint_in_schema(conn, actors):
    req = _request(conn, actors, 700)
    k = _key()
    ps.confirm_payment(conn, actors["payer"], req["token"], k)
    import sqlite3
    with pytest.raises(sqlite3.IntegrityError):
        with db.immediate(conn):
            conn.execute(
                "INSERT INTO payments (id, payer_user_id, merchant_id, amount_centimes, idempotency_key, created_at, "
                "status, source) VALUES ('X1', ?, ?, 100, ?, '2026-12-14T00:00:00.000+01:00', 'BLOCKED', 'live')",
                (actors["payer"]["id"], actors["merchant"]["id"], k))


# 7 ------------------------------------------------------------------ concurrence
def _race(db_path, payer, token, keys):
    results, barrier = [], threading.Barrier(len(keys))

    def worker(k):
        c = db.connect(db_path)
        try:
            barrier.wait()
            r = ps.confirm_payment(c, payer, token, k)
            results.append(("ok", r["payment_id"], r["idempotent_replay"]))
        except ServiceError as e:
            results.append(("err", e.status, e.code))
        finally:
            c.close()

    threads = [threading.Thread(target=worker, args=(k,)) for k in keys]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def test_concurrent_confirmations_single_debit(db_path, conn, actors):
    p = actors["payer"]["id"]
    b = _bal(conn, p)
    req = _request(conn, actors, 2_000)
    res = _race(db_path, actors["payer"], req["token"], [_key() for _ in range(10)])
    oks = [r for r in res if r[0] == "ok"]
    errs = [r for r in res if r[0] == "err"]
    assert len(oks) == 1 and len(errs) == 9
    assert all(e[1] == 409 and e[2] == "TOKEN_ALREADY_USED" for e in errs)
    assert _bal(conn, p) == b - 2_000 * DZD
    assert conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0] == 2
    assert conn.execute("SELECT COUNT(*) FROM payments WHERE source='live'").fetchone()[0] == 1


def test_concurrent_same_key_single_payment(db_path, conn, actors):
    p = actors["payer"]["id"]
    b = _bal(conn, p)
    req = _request(conn, actors, 2_000)
    k = _key()
    res = _race(db_path, actors["payer"], req["token"], [k] * 8)
    assert all(r[0] == "ok" for r in res)
    assert len({r[1] for r in res}) == 1                 # meme paiement pour tous
    assert sum(1 for r in res if r[2] is False) == 1     # un seul traitement reel
    assert _bal(conn, p) == b - 2_000 * DZD


# 8 ------------------------------------------------------------------ solde insuffisant
def test_insufficient_funds(conn, actors):
    low, m = actors["low"]["id"], actors["merchant"]["id"]
    b_l, b_m = _bal(conn, low), _bal(conn, m)
    assert b_l == 500 * DZD
    req = _request(conn, actors, 1_000)
    res = ps.confirm_payment(conn, actors["low"], req["token"], _key())
    assert res["decision"] == "AUTHORIZE" and res["status"] == "REJECTED_FUNDS"
    assert (_bal(conn, low), _bal(conn, m)) == (b_l, b_m)
    assert conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0] == 0
    # montant exactement egal au solde : passe, solde a zero
    req2 = _request(conn, actors, 500)
    assert ps.confirm_payment(conn, actors["low"], req2["token"], _key())["status"] == "SETTLED"
    assert _bal(conn, low) == 0


# 9 ------------------------------------------------------------------ roles
def test_roles_403_and_401(conn, actors):
    for who in ("payer", "merchant"):
        with pytest.raises(ServiceError) as e:
            analyst_service.review_queue(conn, actors[who])
        assert e.value.status == 403
    with pytest.raises(ServiceError) as e:
        ps.create_payment_request(conn, actors["payer"], 100 * DZD)
    assert e.value.status == 403
    req = _request(conn, actors, 100)
    for who in ("merchant", "analyst"):
        with pytest.raises(ServiceError) as e:
            ps.confirm_payment(conn, actors[who], req["token"], _key())
        assert e.value.status == 403
    with pytest.raises(ServiceError) as e:
        auth_service.current_user(conn, None)
    assert e.value.status == 401
    with pytest.raises(ServiceError) as e:
        auth_service.current_user(conn, "faux-jeton")
    assert e.value.status == 401
    s = auth_service.demo_login(conn, actors["analyst"]["id"])
    assert auth_service.current_user(conn, s["session_token"])["role"] == "analyst"


# 10 ----------------------------------------------------------------- rollback
def test_rollback_on_failure_mid_transfer(conn, actors, monkeypatch):
    p, m = actors["payer"]["id"], actors["merchant"]["id"]
    b_p, b_m = _bal(conn, p), _bal(conn, m)
    req = _request(conn, actors, 900)
    audit_before = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]

    def boom(*a, **kw):
        raise RuntimeError("panne simulée entre le débit et le crédit")
    real_credit = ps._credit
    monkeypatch.setattr(ps, "_credit", boom)
    with pytest.raises(RuntimeError):
        ps.confirm_payment(conn, actors["payer"], req["token"], _key(), {"device_id": "D-NEW-RB"})
    assert (_bal(conn, p), _bal(conn, m)) == (b_p, b_m)
    assert conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM payments WHERE source='live'").fetchone()[0] == 0
    assert conn.execute("SELECT status FROM payment_requests WHERE token=?", (req["token"],)).fetchone()[0] == "PENDING"
    assert conn.execute("SELECT COUNT(*) FROM devices WHERE id='D-NEW-RB'").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == audit_before
    assert not conn.in_transaction
    monkeypatch.setattr(ps, "_credit", real_credit)   # fin de la panne (le moteur factice reste imposé)
    # le même jeton reste utilisable après la panne
    assert ps.confirm_payment(conn, actors["payer"], req["token"], _key())["status"] == "SETTLED"


# 11 ----------------------------------------------------------------- etat du moteur
def test_engine_state_read_from_db_in_same_transaction(conn, actors, monkeypatch):
    seen = {}
    real = engine_runtime.score

    def spy(tx, state):
        seen["state"], seen["tx"], seen["in_tx"] = state, tx, conn.in_transaction
        return real(tx, state)
    monkeypatch.setattr(engine_runtime, "score", spy)
    req = _request(conn, actors, 400)
    ps.confirm_payment(conn, actors["payer"], req["token"], _key(), {"device_id": "D-NOUVEAU"})
    st, tx = seen["state"], seen["tx"]
    assert seen["in_tx"] is True
    assert st["payer"]["n"] > 100                             # historique CSV chargé
    assert all(r[0] < tx.timestamp for r in st["payer_recent"])
    assert st["device"] == {"first_seen": None, "n": 0}       # appareil jamais vu
    assert st["merchant"]["n"] > 0 and st["last"] is not None
    assert type(tx.amount_centimes) is int and tx.qr_beneficiary_id == tx.merchant_account_id


# 12 ----------------------------------------------------------------- cas difficile
def test_hard_case_runs_through_real_flow(conn, actors):
    p = actors["payer"]["id"]
    b = _bal(conn, p)
    out = demo_service.run_hard_case(conn, actors["payer"])
    n = len(demo_service.HARD_CASE_AMOUNTS_DZD)
    assert len(out["results"]) == n
    assert conn.execute("SELECT COUNT(*) FROM payment_requests WHERE status='USED'").fetchone()[0] == n
    assert conn.execute("SELECT COUNT(DISTINCT device_id) FROM payments WHERE source='live'").fetchone()[0] == 1
    settled = sum(r["amount_centimes"] for r in out["results"] if r["status"] == "SETTLED")
    assert _bal(conn, p) == b - settled
    assert conn.execute("SELECT SUM(delta_centimes) FROM ledger_entries").fetchone()[0] in (0, None)


def test_merchant_cannot_see_other_merchant_request(conn, actors, demo):
    req = _request(conn, actors, 100)
    other = _user(conn, demo["Commerçant 2"])
    with pytest.raises(ServiceError) as e:
        ps.merchant_request_status(conn, other, req["token"])
    assert e.value.status == 404
    assert ps.merchant_request_status(conn, actors["merchant"], req["token"])["status"] == "PENDING"
