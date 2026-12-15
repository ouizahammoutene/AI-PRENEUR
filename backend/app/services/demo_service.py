"""Cas difficile officiel : serie de petits paiements depuis un NOUVEL appareil.

Passe par le VRAI flux (create_payment_request -> jeton -> confirm_payment) : memes
controles, meme moteur, memes ecritures. DONNEES SYNTHETIQUES. Avec le vrai moteur (Phase 2), les premiers paiements
peuvent passer ; la suite de la rafale doit etre mise en examen ou bloquee (test dedie).
"""
from __future__ import annotations

import secrets
import sqlite3
from typing import Optional

from .. import config
from ..errors import not_found
from . import payment_service
from .auth_service import require_role

HARD_CASE_AMOUNTS_DZD = [400, 350, 500, 450, 300, 600, 550, 400]


def _pick_merchant(conn: sqlite3.Connection, payer_id: str, merchant_id: Optional[str]) -> sqlite3.Row:
    if merchant_id:
        row = conn.execute("SELECT m.*, u.role FROM merchants m JOIN users u ON u.id=m.user_id WHERE m.id=?",
                           (merchant_id,)).fetchone()
    else:  # commercant le plus frequent du payeur (plausible : seul l'appareil est nouveau)
        row = conn.execute(
            "SELECT m.*, u.role FROM payments p JOIN merchants m ON m.id=p.merchant_id JOIN users u ON u.id=m.user_id "
            "WHERE p.payer_user_id=? GROUP BY m.id ORDER BY COUNT(*) DESC LIMIT 1", (payer_id,)).fetchone()
        if row is None:
            row = conn.execute("SELECT m.*, u.role FROM merchants m JOIN users u ON u.id=m.user_id "
                               "ORDER BY m.id LIMIT 1").fetchone()
    if row is None:
        raise not_found("Commerçant introuvable.")
    return row


def run_hard_case(conn: sqlite3.Connection, payer_user: dict, merchant_id: Optional[str] = None,
                  amounts_dzd: Optional[list[int]] = None, device_os: str = "Android") -> dict:
    require_role(payer_user, "payer")
    m = _pick_merchant(conn, payer_user["id"], merchant_id)
    merchant_user = {"id": m["user_id"], "role": "merchant"}
    device_id = "DNEW-" + secrets.token_hex(4).upper()
    results = []
    for amount_dzd in (amounts_dzd or HARD_CASE_AMOUNTS_DZD):
        req = payment_service.create_payment_request(conn, merchant_user, int(amount_dzd) * 100,
                                                     actor="demo:hard-case")
        res = payment_service.confirm_payment(
            conn, payer_user, req["token"], "hc-" + secrets.token_hex(8),
            signals={"device_id": device_id, "device_os": device_os, "lat": m["lat"], "lon": m["lon"]},
            actor="demo:hard-case")
        results.append({k: res[k] for k in ("payment_id", "amount_centimes", "decision", "status", "score", "reasons")})
    return {
        "scenario": "Rafale de petits paiements depuis un nouvel appareil (données synthétiques)",
        "payer_id": payer_user["id"], "merchant_id": m["id"], "new_device_id": device_id,
        "results": results,
        "note": "Données synthétiques. Une alerte (REVIEW/BLOCK) n'est pas une fraude confirmée : elle part en file d'examen.",
    }
