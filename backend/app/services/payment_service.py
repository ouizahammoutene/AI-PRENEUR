"""Demandes de paiement QR, confirmation, transfert atomique (CONTRAT.md §4).

Invariants :
- montant, commercant et beneficiaire viennent TOUJOURS de payment_requests (base) ;
- le payeur est l'utilisateur de la session ; qr_age_s est calcule ici ;
- une confirmation = UNE transaction SQL (BEGIN IMMEDIATE) : verrou du jeton, etat du
  moteur, score, transfert eventuel, paiement, alerte, audit. Toute erreur => ROLLBACK ;
- seul AUTHORIZE (avec solde suffisant) deplace de l'argent ; REVIEW/BLOCK : aucun solde.
"""
from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timedelta
from typing import Optional

from engine.contract import Decision, QRType, Transaction

from .. import config, db
from ..errors import ServiceError, not_found
from . import audit_service, engine_runtime
from .auth_service import require_role

MAX_IDEMPOTENCY_KEY_LEN = 100


# ---------------------------------------------------------------- demandes (commercant)

def create_payment_request(conn: sqlite3.Connection, merchant_user: dict, amount_centimes,
                           now: Optional[datetime] = None, actor: Optional[str] = None) -> dict:
    require_role(merchant_user, "merchant")
    if type(amount_centimes) is not int:  # bool, float, str refuses : argent = entier
        raise ServiceError(422, "AMOUNT_NOT_INTEGER", "Le montant doit être un entier en centimes.")
    if amount_centimes <= 0 or amount_centimes > config.MAX_REQUEST_AMOUNT_CENTIMES:
        raise ServiceError(422, "AMOUNT_OUT_OF_RANGE", "Montant hors limites.")
    now = now or config.now()
    with db.immediate(conn):
        m = conn.execute("SELECT id, account_id FROM merchants WHERE user_id=?",
                         (merchant_user["id"],)).fetchone()
        if m is None:
            raise not_found("Aucun commerce associé à ce compte.")
        token = secrets.token_urlsafe(24)
        expires = now + timedelta(seconds=config.PAYMENT_REQUEST_TTL_S)
        cur = conn.execute(
            "INSERT INTO payment_requests (token, merchant_id, amount_centimes, beneficiary_account_id, "
            "qr_type, status, created_at, expires_at) VALUES (?,?,?,?, 'dynamic', 'PENDING', ?, ?)",
            (token, m["id"], amount_centimes, m["account_id"], config.fmt(now), config.fmt(expires)),
        )
        audit_service.log(conn, actor or merchant_user["id"], "PAYMENT_REQUEST_CREATED",
                          "payment_request", cur.lastrowid,
                          {"merchant_id": m["id"], "amount_centimes": amount_centimes}, ts=config.fmt(now))
    return {
        "token": token,
        "pay_url": f"{config.PUBLIC_BASE_URL}/pay/{token}",
        "merchant_id": m["id"],
        "amount_centimes": amount_centimes,
        "expires_at": config.fmt(expires),
        "status": "PENDING",
    }


def _effective_status(req: sqlite3.Row, now_s: str) -> str:
    if req["status"] == "PENDING" and req["expires_at"] <= now_s:
        return "EXPIRED"
    return req["status"]


def merchant_request_status(conn: sqlite3.Connection, merchant_user: dict, token: str,
                            now: Optional[datetime] = None) -> dict:
    require_role(merchant_user, "merchant")
    now_s = config.fmt(now or config.now())
    req = conn.execute(
        "SELECT r.*, m.user_id AS owner FROM payment_requests r JOIN merchants m ON m.id=r.merchant_id "
        "WHERE r.token=?", (token,)).fetchone()
    if req is None or req["owner"] != merchant_user["id"]:
        raise not_found("Demande introuvable.")
    pay = conn.execute("SELECT id, decision, status, created_at FROM payments WHERE request_id=?",
                       (req["id"],)).fetchone()
    return {
        "token": token, "merchant_id": req["merchant_id"], "amount_centimes": req["amount_centimes"],
        "status": _effective_status(req, now_s), "created_at": req["created_at"],
        "expires_at": req["expires_at"], "payment": dict(pay) if pay else None,
    }


def merchant_payments(conn: sqlite3.Connection, merchant_user: dict, limit: int = 100) -> list[dict]:
    require_role(merchant_user, "merchant")
    rows = conn.execute(
        "SELECT p.id, p.payer_user_id, p.amount_centimes, p.decision, p.status, p.created_at, p.source "
        "FROM payments p JOIN merchants m ON m.id=p.merchant_id WHERE m.user_id=? "
        "ORDER BY p.created_at DESC LIMIT ?", (merchant_user["id"], min(int(limit), 500))).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------- consultation (payeur)

def view_payment_request(conn: sqlite3.Connection, payer_user: dict, token: str,
                         now: Optional[datetime] = None) -> dict:
    require_role(payer_user, "payer")
    now = now or config.now()
    now_s = config.fmt(now)
    req = conn.execute(
        "SELECT r.*, m.name AS merchant_name, m.category, m.wilaya, m.lat, m.lon FROM payment_requests r "
        "JOIN merchants m ON m.id = r.merchant_id WHERE r.token=?", (token,)).fetchone()
    if req is None:
        raise not_found("Lien de paiement invalide.")
    with db.immediate(conn):
        audit_service.log(conn, payer_user["id"], "PAYMENT_REQUEST_VIEWED", "payment_request",
                          req["id"], ts=now_s)
    return {
        "merchant_id": req["merchant_id"], "merchant_name": req["merchant_name"],
        "merchant_category": req["category"], "merchant_wilaya": req["wilaya"],
        "merchant_lat": req["lat"], "merchant_lon": req["lon"],
        "amount_centimes": req["amount_centimes"], "expires_at": req["expires_at"],
        "status": _effective_status(req, now_s),
    }


# ---------------------------------------------------------------- confirmation (payeur)

def _new_payment_id() -> str:
    return "L" + secrets.token_hex(8).upper()


def _check_signals(signals: dict) -> dict:
    out = {}
    dev = signals.get("device_id")
    if dev is not None and (not isinstance(dev, str) or not 1 <= len(dev) <= 64):
        raise ServiceError(422, "BAD_DEVICE", "Identifiant d'appareil invalide.")
    out["device_id"] = dev
    os_ = signals.get("device_os")
    out["device_os"] = os_ if isinstance(os_, str) and len(os_) <= 32 else None
    for k, lo, hi in (("lat", -90, 90), ("lon", -180, 180)):
        v = signals.get(k)
        if v is not None:
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
                raise ServiceError(422, "BAD_LOCATION", "Position invalide.")
            v = float(v)
        out[k] = v
    return out


def _debit(conn, wallet_id: int, amount: int, now_s: str) -> int:
    cur = conn.execute(
        "UPDATE wallets SET balance_centimes = balance_centimes - ?, updated_at=? "
        "WHERE id=? AND balance_centimes >= ?", (amount, now_s, wallet_id, amount))
    if cur.rowcount != 1:
        raise ServiceError(409, "DEBIT_FAILED", "Débit impossible.")
    return conn.execute("SELECT balance_centimes FROM wallets WHERE id=?", (wallet_id,)).fetchone()[0]


def _credit(conn, wallet_id: int, amount: int, now_s: str) -> int:
    cur = conn.execute(
        "UPDATE wallets SET balance_centimes = balance_centimes + ?, updated_at=? WHERE id=?",
        (amount, now_s, wallet_id))
    if cur.rowcount != 1:
        raise ServiceError(500, "CREDIT_FAILED", "Crédit impossible.")
    return conn.execute("SELECT balance_centimes FROM wallets WHERE id=?", (wallet_id,)).fetchone()[0]


def _ledger(conn, payment_id: str, wallet_id: int, delta: int, after: int, now_s: str) -> None:
    conn.execute(
        "INSERT INTO ledger_entries (payment_id, wallet_id, delta_centimes, balance_after_centimes, created_at) "
        "VALUES (?,?,?,?,?)", (payment_id, wallet_id, delta, after, now_s))


def _transfer(conn, payment_id: str, payer_wallet: int, benef_wallet: int, amount: int, now_s: str) -> int:
    """Debit + credit + 2 lignes de ledger. Appele DANS la transaction de confirmation."""
    payer_after = _debit(conn, payer_wallet, amount, now_s)
    _ledger(conn, payment_id, payer_wallet, -amount, payer_after, now_s)
    benef_after = _credit(conn, benef_wallet, amount, now_s)
    _ledger(conn, payment_id, benef_wallet, amount, benef_after, now_s)
    return payer_after


STATUS_LABELS = {
    "SETTLED": "Paiement effectué.",
    "HELD_REVIEW": "Paiement en attente d'examen par un analyste. Aucun montant n'a été débité.",
    "BLOCKED": "Paiement bloqué. Aucun montant n'a été débité.",
    "REJECTED_FUNDS": "Solde insuffisant. Aucun montant n'a été débité.",
}


def confirm_payment(conn: sqlite3.Connection, payer_user: dict, token: str, idempotency_key,
                    signals: Optional[dict] = None, now: Optional[datetime] = None,
                    actor: Optional[str] = None) -> dict:
    """Confirme un paiement. Le corps client ne contient QUE la cle et les signaux :
    tout autre champ (montant, commercant...) est ignore par construction."""
    require_role(payer_user, "payer")
    if not isinstance(idempotency_key, str) or not 8 <= len(idempotency_key) <= MAX_IDEMPOTENCY_KEY_LEN:
        raise ServiceError(422, "BAD_IDEMPOTENCY_KEY", "Clé d'idempotence invalide (8 à 100 caractères).")
    sig = _check_signals(signals or {})
    now = now or config.now()
    now_s = config.fmt(now)
    payer_id = payer_user["id"]
    actor = actor or payer_id
    deferred_error: Optional[ServiceError] = None

    with db.immediate(conn):
        # 1. Idempotence : meme (payeur, cle) => meme reponse, aucune ecriture.
        prev = conn.execute(
            "SELECT p.response_json, r.token FROM payments p JOIN payment_requests r ON r.id=p.request_id "
            "WHERE p.payer_user_id=? AND p.idempotency_key=?", (payer_id, idempotency_key)).fetchone()
        if prev is not None:
            if prev["token"] != token:
                raise ServiceError(409, "IDEMPOTENCY_KEY_REUSED", "Clé d'idempotence déjà utilisée pour un autre paiement.")
            resp = json.loads(prev["response_json"])
            resp["idempotent_replay"] = True
            return resp

        # 2. Jeton : existe, PENDING, non expire ; verrou par UPDATE conditionnel.
        req = conn.execute("SELECT * FROM payment_requests WHERE token=?", (token,)).fetchone()
        if req is None:
            raise not_found("Lien de paiement invalide.")
        if req["status"] == "USED":
            audit_service.log(conn, actor, "REPLAY_REJECTED", "payment_request", req["id"], ts=now_s)
            deferred_error = ServiceError(409, "TOKEN_ALREADY_USED", "Ce QR a déjà été utilisé.")
        elif req["status"] in ("EXPIRED", "CANCELLED") or req["expires_at"] <= now_s:
            if req["status"] == "PENDING":
                conn.execute("UPDATE payment_requests SET status='EXPIRED' WHERE id=? AND status='PENDING'",
                             (req["id"],))
            audit_service.log(conn, actor, "EXPIRED_TOKEN_REJECTED", "payment_request", req["id"], ts=now_s)
            deferred_error = ServiceError(410, "TOKEN_EXPIRED", "Ce QR a expiré.")
        else:
            cur = conn.execute(
                "UPDATE payment_requests SET status='USED', used_at=? "
                "WHERE id=? AND status='PENDING' AND expires_at > ?", (now_s, req["id"], now_s))
            if cur.rowcount != 1:  # ne doit pas arriver sous BEGIN IMMEDIATE, garde-fou
                raise ServiceError(409, "TOKEN_ALREADY_USED", "Ce QR a déjà été utilisé.")

        if deferred_error is None:
            response = _score_and_settle(conn, req, payer_id, idempotency_key, sig, now, now_s, actor)
    if deferred_error is not None:
        raise deferred_error  # apres COMMIT : l'audit du refus est conserve
    return response


def build_transaction(req, merchant, payer_id, sig, now, payment_id) -> Transaction:
    """Transaction soumise au moteur (utilisée par le vrai flux ET par les simulations de démo)."""
    qr_age_s = max(0.0, (now - config.parse(req["created_at"])).total_seconds())  # calcule serveur
    return Transaction(
        transaction_id=payment_id, timestamp=now, payer_id=payer_id, merchant_id=merchant["id"],
        amount_centimes=req["amount_centimes"], qr_type=QRType(req["qr_type"]),
        qr_age_s=qr_age_s if req["qr_type"] == "dynamic" else None,
        device_id=sig["device_id"], device_os=sig["device_os"],
        payer_lat=sig["lat"], payer_lon=sig["lon"],
        merchant_lat=merchant["lat"], merchant_lon=merchant["lon"],
        merchant_category=merchant["category"],
        qr_beneficiary_id=req["beneficiary_account_id"], merchant_account_id=merchant["account_id"],
    )


def _score_and_settle(conn, req, payer_id, idem_key, sig, now, now_s, actor) -> dict:
    merchant = conn.execute("SELECT * FROM merchants WHERE id=?", (req["merchant_id"],)).fetchone()
    amount = req["amount_centimes"]                       # relu en base
    payment_id = _new_payment_id()
    tx = build_transaction(req, merchant, payer_id, sig, now, payment_id)
    state = engine_runtime.build_state(conn, payer_id, merchant["id"], now_s, sig["device_id"])
    result = engine_runtime.score(tx, state)

    payer_wallet = conn.execute("SELECT id, balance_centimes FROM wallets WHERE owner_user_id=?",
                                (payer_id,)).fetchone()
    benef_wallet = conn.execute("SELECT id FROM wallets WHERE account_id=?",
                                (req["beneficiary_account_id"],)).fetchone()
    if payer_wallet is None or benef_wallet is None:
        raise ServiceError(500, "WALLET_MISSING", "Portefeuille introuvable.")

    # Paiement enregistre AVANT le ledger (cle etrangere) ; statut final mis a jour ensuite.
    if result.decision == Decision.AUTHORIZE:
        status = "SETTLED" if payer_wallet["balance_centimes"] >= amount else "REJECTED_FUNDS"
    elif result.decision == Decision.REVIEW:
        status = "HELD_REVIEW"
    else:
        status = "BLOCKED"
    reasons = [r.model_dump() for r in result.explanation.reasons]
    conn.execute(
        "INSERT INTO payments (id, request_id, payer_user_id, merchant_id, amount_centimes, qr_type, qr_age_s, "
        "beneficiary_account_id, idempotency_key, device_id, device_os, payer_lat, payer_lon, created_at, "
        "score, decision, model_version, reasons_json, status, source, model_proba, rule_floor, features_json) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'live', ?,?,?)",
        (payment_id, req["id"], payer_id, merchant["id"], amount, req["qr_type"], tx.qr_age_s,
         req["beneficiary_account_id"], idem_key, sig["device_id"], sig["device_os"], sig["lat"], sig["lon"],
         now_s, result.score, result.decision.value, result.model_version,
         json.dumps(reasons, ensure_ascii=False), status, result.model_proba,
         json.dumps({"garde_fous": result.rule_floor or [], "review_threshold": result.review_threshold,
                     "block_threshold": result.block_threshold}), json.dumps(result.features, ensure_ascii=False)))

    balance_after = payer_wallet["balance_centimes"]
    if status == "SETTLED":
        balance_after = _transfer(conn, payment_id, payer_wallet["id"], benef_wallet["id"], amount, now_s)
        audit_service.log(conn, actor, "TRANSFER_SETTLED", "payment", payment_id,
                          {"amount_centimes": amount, "to": req["beneficiary_account_id"]}, ts=now_s)
    elif status == "REJECTED_FUNDS":   # refus pour solde insuffisant : tracé (aucun débit, comportement inchangé)
        audit_service.log(conn, actor, "PAYMENT_REJECTED_FUNDS", "payment", payment_id,
                          {"amount_centimes": amount, "balance_centimes": payer_wallet["balance_centimes"]}, ts=now_s)
    elif status in ("HELD_REVIEW", "BLOCKED"):
        conn.execute("INSERT INTO alerts (payment_id, decision, status, created_at) VALUES (?,?, 'OPEN', ?)",
                     (payment_id, result.decision.value, now_s))
    if sig["device_id"]:
        conn.execute("INSERT OR IGNORE INTO devices (id, user_id, os, first_seen_at) VALUES (?,?,?,?)",
                     (sig["device_id"], payer_id, sig["device_os"], now_s))

    audit_service.log(conn, actor, "PAYMENT_DECIDED", "payment", payment_id,
                      {"decision": result.decision.value, "status": status, "score": result.score,
                       "model_version": result.model_version}, ts=now_s)

    response = {
        "payment_id": payment_id, "decision": result.decision.value, "status": status,
        "status_label": STATUS_LABELS[status], "amount_centimes": amount,
        "merchant_id": merchant["id"], "merchant_name": merchant["name"],
        "score": result.score, "reasons": reasons, "model_version": result.model_version,
        "payer_balance_centimes": balance_after, "created_at": now_s, "idempotent_replay": False,
    }
    conn.execute("UPDATE payments SET response_json=? WHERE id=?",
                 (json.dumps(response, ensure_ascii=False), payment_id))
    return response


# ---------------------------------------------------------------- historique portefeuille

def wallet_history(conn: sqlite3.Connection, user: dict, limit: int = 100) -> dict:
    w = conn.execute("SELECT id, account_id, balance_centimes FROM wallets WHERE owner_user_id=?",
                     (user["id"],)).fetchone()
    if w is None:
        raise not_found("Aucun portefeuille.")
    rows = conn.execute(
        "SELECT l.payment_id, l.delta_centimes, l.balance_after_centimes, l.created_at, p.merchant_id, "
        "p.payer_user_id FROM ledger_entries l JOIN payments p ON p.id=l.payment_id "
        "WHERE l.wallet_id=? ORDER BY l.id DESC LIMIT ?", (w["id"], min(int(limit), 500))).fetchall()
    attempts = []
    if user["role"] == "payer":
        attempts = [dict(r) for r in conn.execute(
            "SELECT id, merchant_id, amount_centimes, decision, status, created_at FROM payments "
            "WHERE payer_user_id=? AND source='live' ORDER BY created_at DESC LIMIT 50", (user["id"],))]
    return {"account_id": w["account_id"], "balance_centimes": w["balance_centimes"],
            "entries": [dict(r) for r in rows], "live_payments": attempts}
