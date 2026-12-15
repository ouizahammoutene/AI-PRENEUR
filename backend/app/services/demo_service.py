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
from ..db import immediate as db_immediate
from ..errors import ServiceError, not_found
from . import audit_service, engine_runtime, payment_service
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


# ------------------------------------------------------------------ simulation « QR dynamique altéré »

ALTERED_QR_AMOUNT_DZD = 1850


def simulate_altered_qr(conn: sqlite3.Connection, payer_user: dict, merchant_id: Optional[str] = None) -> dict:
    """SIMULATION de démo : un QR dynamique dont le compte bénéficiaire a été remplacé par un autre compte.

    - même construction de transaction et même moteur que le vrai flux (payment_service.build_transaction,
      engine_runtime.build_state / engine_runtime.score) ;
    - AUCUNE écriture dans payments, ledger_entries, alerts, devices : la simulation ne déplace aucun argent,
      ne modifie pas l'état comportemental du payeur et n'entre dans AUCUNE statistique live ;
    - tracée uniquement dans audit_log (action DEMO_SIMULATION, entité « simulation »).
    """
    if not config.DEMO_SIMULATIONS:
        raise ServiceError(403, "SIMULATIONS_DISABLED", "Simulations de démo désactivées (QRS_DEMO_SIMULATIONS=0).")
    require_role(payer_user, "payer")
    m = _pick_merchant(conn, payer_user["id"], merchant_id)
    altered = conn.execute("SELECT account_id FROM merchants WHERE id<>? ORDER BY id LIMIT 1", (m["id"],)).fetchone()
    if altered is None:
        raise not_found("Aucun autre compte disponible pour la simulation.")
    dev = conn.execute("SELECT device_id, device_os FROM payments WHERE payer_user_id=? AND device_id IS NOT NULL "
                       "GROUP BY device_id ORDER BY COUNT(*) DESC LIMIT 1", (payer_user["id"],)).fetchone()
    now = config.now()
    now_s = config.fmt(now)
    req = {"merchant_id": m["id"], "amount_centimes": ALTERED_QR_AMOUNT_DZD * 100, "qr_type": "dynamic",
           "created_at": config.fmt(now - config.timedelta(seconds=20)), "beneficiary_account_id": altered["account_id"]}
    sig = {"device_id": dev["device_id"] if dev else None, "device_os": dev["device_os"] if dev else None,
           "lat": m["lat"], "lon": m["lon"]}
    sim_id = "SIM-" + secrets.token_hex(6).upper()
    tx = payment_service.build_transaction(req, m, payer_user["id"], sig, now, sim_id)
    state = engine_runtime.build_state(conn, payer_user["id"], m["id"], now_s, sig["device_id"])
    result = engine_runtime.score(tx, state)
    reasons = [r.model_dump() for r in result.explanation.reasons]
    out = {
        "simulation": "qr_dynamique_altere", "simulation_id": sim_id,
        "titre": "Simulation : QR dynamique altéré",
        "description": "Le QR présenté au client indique un compte bénéficiaire différent du compte du commerçant. "
                       "Simulation : aucun QR réel n'a été modifié, aucun paiement n'est enregistré, aucun argent n'est déplacé.",
        "merchant_id": m["id"], "merchant_name": m["name"], "compte_commercant": m["account_id"],
        "compte_beneficiaire_qr": altered["account_id"], "amount_centimes": req["amount_centimes"],
        "decision": result.decision.value, "score": result.score, "probabilite_modele": result.model_proba,
        "seuil_review": result.review_threshold, "seuil_block": result.block_threshold,
        "garde_fous_plancher": result.rule_floor or [], "reasons": reasons, "model_version": result.model_version,
        "enregistre_dans_les_statistiques": False,
    }
    with db_immediate(conn):
        audit_service.log(conn, payer_user["id"], "DEMO_SIMULATION", "simulation", sim_id,
                          {k: out[k] for k in ("simulation", "merchant_id", "compte_beneficiaire_qr", "amount_centimes",
                                               "decision", "score", "probabilite_modele", "garde_fous_plancher")}, ts=now_s)
    return out
