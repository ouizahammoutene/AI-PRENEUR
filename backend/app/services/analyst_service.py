"""Service analyste : transactions, file de revue, détail, verdicts, rapports, audit.

Règles du brief :
- une alerte (REVIEW/BLOCK) n'est JAMAIS une fraude confirmée ; seule une décision humaine
  (verdict CONFIRMED_FRAUD) en est une. Les verdicts simulés (simulated=1) sont comptés à part ;
- un verdict ne déplace AUCUN argent (V1 : LEGITIMATE ne déclenche pas de transfert) ;
- TRANSFERRED = dossier transmis à une autre équipe : reste « en attente » dans les rapports.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Optional

from .. import config, db
from ..errors import ServiceError, not_found
from . import audit_service
from .auth_service import require_role

VERDICTS = ("CONFIRMED_FRAUD", "LEGITIMATE", "TRANSFERRED")
DECISIONS = ("AUTHORIZE", "REVIEW", "BLOCK")
STATUSES = ("SETTLED", "HELD_REVIEW", "BLOCKED", "REJECTED_FUNDS")

_LATEST_VERDICT = """(SELECT v.verdict FROM analyst_verdicts v WHERE v.alert_id = a.id ORDER BY v.id DESC LIMIT 1)"""
_LATEST_SIM = """(SELECT v.simulated FROM analyst_verdicts v WHERE v.alert_id = a.id ORDER BY v.id DESC LIMIT 1)"""


def _reasons(js: Optional[str]) -> list:
    return json.loads(js) if js else []


def review_queue(conn: sqlite3.Connection, user: dict, limit: int = 200) -> list[dict]:
    require_role(user, "analyst")
    rows = conn.execute(
        "SELECT a.id AS alert_id, a.decision, a.status AS alert_status, a.created_at, p.id AS payment_id, "
        "p.payer_user_id, p.merchant_id, m.name AS merchant_name, p.amount_centimes, p.score, p.reasons_json "
        "FROM alerts a JOIN payments p ON p.id=a.payment_id JOIN merchants m ON m.id=p.merchant_id "
        "WHERE a.status='OPEN' "
        "ORDER BY CASE a.decision WHEN 'REVIEW' THEN 0 ELSE 1 END, p.score DESC, a.id LIMIT ?",
        (min(int(limit), 1000),)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["reasons"] = _reasons(d.pop("reasons_json"))
        out.append(d)
    return out


def list_transactions(conn: sqlite3.Connection, user: dict, *, decision: Optional[str] = None,
                      status: Optional[str] = None, source: str = "live", payer_id: Optional[str] = None,
                      merchant_id: Optional[str] = None, date_from: Optional[str] = None,
                      date_to: Optional[str] = None, limit: int = 100, offset: int = 0) -> dict:
    require_role(user, "analyst")
    where, args = [], []
    if decision:
        if decision not in DECISIONS:
            raise ServiceError(422, "BAD_FILTER", "Décision inconnue.")
        where.append("p.decision = ?"); args.append(decision)
    if status:
        if status not in STATUSES:
            raise ServiceError(422, "BAD_FILTER", "Statut inconnu.")
        where.append("p.status = ?"); args.append(status)
    if source in ("live", "seed_csv"):
        where.append("p.source = ?"); args.append(source)
    elif source != "all":
        raise ServiceError(422, "BAD_FILTER", "Source inconnue.")
    if payer_id:
        where.append("p.payer_user_id = ?"); args.append(payer_id)
    if merchant_id:
        where.append("p.merchant_id = ?"); args.append(merchant_id)
    if date_from:
        where.append("p.created_at >= ?"); args.append(date_from)
    if date_to:
        where.append("p.created_at < ?"); args.append(date_to)
    w = ("WHERE " + " AND ".join(where)) if where else ""
    total = conn.execute(f"SELECT COUNT(*) FROM payments p {w}", args).fetchone()[0]
    rows = conn.execute(
        f"SELECT p.id, p.created_at, p.payer_user_id, p.merchant_id, m.name AS merchant_name, p.amount_centimes, "
        f"p.decision, p.status, p.score, p.source, p.device_id, a.id AS alert_id, a.status AS alert_status, "
        f"{_LATEST_VERDICT} AS verdict "
        f"FROM payments p JOIN merchants m ON m.id=p.merchant_id LEFT JOIN alerts a ON a.payment_id=p.id {w} "
        f"ORDER BY p.created_at DESC, p.id DESC LIMIT ? OFFSET ?",
        args + [min(max(int(limit), 1), 500), max(int(offset), 0)]).fetchall()
    return {"total": total, "items": [dict(r) for r in rows]}


def score_breakdown(d: dict) -> Optional[dict]:
    """Décomposition du score affiché (= max(probabilité du modèle, plancher des règles)).
    Retire les colonnes brutes de d. None pour l'historique non scoré ; champs à None quand la
    valeur n'a pas été enregistrée (paiements antérieurs à la v1.1)."""
    proba = d.pop("model_proba", None)
    floor = d.pop("rule_floor", None)
    feats = d.pop("features_json", None)
    if d.get("decision") is None:
        return None
    fl = json.loads(floor) if floor else None
    return {"enregistre": proba is not None, "score_affiche": d.get("score"), "probabilite_modele": proba,
            "seuil_review": fl["review_threshold"] if fl else None, "seuil_block": fl["block_threshold"] if fl else None,
            "garde_fous_plancher": fl["garde_fous"] if fl else None, "decision": d["decision"],
            "features": json.loads(feats) if feats else None}


def payment_detail(conn: sqlite3.Connection, user: dict, payment_id: str) -> dict:
    require_role(user, "analyst")
    p = conn.execute(
        "SELECT p.*, m.name AS merchant_name, m.category AS merchant_category, m.wilaya AS merchant_wilaya, "
        "m.account_id AS merchant_account_id, m.lat AS merchant_lat, m.lon AS merchant_lon, "
        "u.home_wilaya AS payer_home_wilaya, u.created_at AS payer_created_at "
        "FROM payments p JOIN merchants m ON m.id=p.merchant_id JOIN users u ON u.id=p.payer_user_id WHERE p.id=?",
        (payment_id,)).fetchone()
    if p is None:
        raise not_found("Paiement introuvable.")
    d = dict(p)
    d.pop("response_json", None)
    d.pop("idempotency_key", None)
    d["reasons"] = _reasons(d.pop("reasons_json"))
    d["score_breakdown"] = score_breakdown(d)
    alert = conn.execute("SELECT * FROM alerts WHERE payment_id=?", (payment_id,)).fetchone()
    d["alert"] = dict(alert) if alert else None
    d["verdicts"] = [dict(r) for r in conn.execute(
        "SELECT verdict, analyst, comment, simulated, created_at FROM analyst_verdicts WHERE alert_id=? ORDER BY id",
        (alert["id"],))] if alert else []
    d["ledger"] = [dict(r) for r in conn.execute(
        "SELECT wallet_id, delta_centimes, balance_after_centimes, created_at FROM ledger_entries WHERE payment_id=?",
        (payment_id,))]
    ctx = conn.execute(
        "SELECT COUNT(*) AS n, COUNT(DISTINCT device_id) AS n_devices, COUNT(DISTINCT merchant_id) AS n_merchants "
        "FROM payments WHERE payer_user_id=? AND created_at < ?", (d["payer_user_id"], d["created_at"])).fetchone()
    d["payer_context"] = dict(ctx)
    d["payer_context"]["device_seen_before"] = conn.execute(
        "SELECT COUNT(*) FROM payments WHERE payer_user_id=? AND device_id=? AND created_at < ?",
        (d["payer_user_id"], d["device_id"], d["created_at"])).fetchone()[0] if d["device_id"] else 0
    d["payer_recent"] = [dict(r) for r in conn.execute(
        "SELECT p.id, p.created_at, p.merchant_id, p.amount_centimes, p.device_id, p.decision, p.status "
        "FROM payments p WHERE p.payer_user_id=? AND p.created_at <= ? ORDER BY p.created_at DESC LIMIT 12",
        (d["payer_user_id"], d["created_at"]))]
    return d


def record_verdict(conn: sqlite3.Connection, user: dict, alert_id: int, verdict, comment="",
                   simulated: bool = False) -> dict:
    require_role(user, "analyst")
    if verdict not in VERDICTS:
        raise ServiceError(422, "BAD_VERDICT", "Verdict inconnu (CONFIRMED_FRAUD, LEGITIMATE, TRANSFERRED).")
    if not isinstance(comment, str) or len(comment) > 1000:
        raise ServiceError(422, "BAD_COMMENT", "Commentaire invalide (1000 caractères max).")
    now_s = config.fmt(config.now())
    with db.immediate(conn):
        a = conn.execute("SELECT * FROM alerts WHERE id=?", (alert_id,)).fetchone()
        if a is None:
            raise not_found("Alerte introuvable.")
        last = conn.execute("SELECT verdict FROM analyst_verdicts WHERE alert_id=? ORDER BY id DESC LIMIT 1",
                            (alert_id,)).fetchone()
        if last is not None and last["verdict"] in ("CONFIRMED_FRAUD", "LEGITIMATE"):
            raise ServiceError(409, "ALREADY_QUALIFIED", "Cette alerte a déjà été qualifiée.")
        conn.execute("INSERT INTO analyst_verdicts (alert_id, verdict, analyst, comment, simulated, created_at) "
                     "VALUES (?,?,?,?,?,?)", (alert_id, verdict, user["id"], comment, int(simulated), now_s))
        conn.execute("UPDATE alerts SET status='CLOSED' WHERE id=?", (alert_id,))
        audit_service.log(conn, user["id"], "ANALYST_VERDICT", "alert", alert_id,
                          {"verdict": verdict, "payment_id": a["payment_id"], "simulated": bool(simulated)}, ts=now_s)
    return {"alert_id": alert_id, "payment_id": a["payment_id"], "verdict": verdict, "simulated": bool(simulated),
            "note": "Verdict enregistré. Aucun solde n'a été modifié."}


def reports(conn: sqlite3.Connection, user: dict) -> dict:
    require_role(user, "analyst")
    rows = conn.execute(
        f"SELECT a.id, a.decision, a.status, p.amount_centimes, {_LATEST_VERDICT} AS verdict, {_LATEST_SIM} AS sim "
        f"FROM alerts a JOIN payments p ON p.id=a.payment_id").fetchall()

    def bucket(r):
        if r["verdict"] is None or r["verdict"] == "TRANSFERRED":
            return "en_attente"
        return "fraudes_confirmees" if r["verdict"] == "CONFIRMED_FRAUD" else "fausses_alertes"

    def empty():
        return {"total": 0, "REVIEW": 0, "BLOCK": 0, "montant_centimes": 0}

    human = {k: empty() for k in ("fraudes_confirmees", "fausses_alertes", "en_attente")}
    simulated = {k: empty() for k in ("fraudes_confirmees", "fausses_alertes")}
    for r in rows:
        b = bucket(r)
        target = simulated if (r["sim"] == 1 and b != "en_attente") else human
        e = target[b]
        e["total"] += 1
        e[r["decision"]] += 1
        e["montant_centimes"] += r["amount_centimes"]
    live = conn.execute("SELECT decision, status, COUNT(*) AS n, SUM(amount_centimes) AS amt FROM payments "
                        "WHERE source='live' GROUP BY decision, status").fetchall()
    out = {
        "alertes_total": len(rows),
        "humain": human,
        "simule": simulated,
        "paiements_en_direct": [dict(r) for r in live],
        "definitions": {
            "fraudes_confirmees": "Alertes qualifiées CONFIRMED_FRAUD par un analyste.",
            "fausses_alertes": "Alertes qualifiées LEGITIMATE par un analyste (paiement légitime signalé à tort).",
            "en_attente": "Alertes sans verdict ou transmises (TRANSFERRED) : ni fraude ni fausse alerte à ce stade.",
            "simule": "Verdicts générés par un script de démonstration (simulated=1), jamais mélangés aux verdicts humains.",
            "regle": "Une alerte du système n'est jamais une fraude confirmée.",
        },
    }
    m = _load_metrics()
    if m:
        prod = m["systemes"][m["production_system"]]["test"]
        out["evaluation_hors_ligne"] = {
            "source": "Étiquettes synthétiques du jeu de test (jours 51-60), données synthétiques",
            "fraudes_signalees": prod["fraudes_signalees"], "legitimes_signales_a_tort": prod["legitimes_signales_a_tort"],
            "fraudes_manquees": prod["fraudes_manquees"], "precision": prod["precision"], "rappel": prod["recall"],
        }
    return out


def audit_log(conn: sqlite3.Connection, user: dict, action: Optional[str] = None, limit: int = 200) -> list[dict]:
    require_role(user, "analyst")
    q, args = "SELECT * FROM audit_log", []
    if action:
        q += " WHERE action = ?"; args.append(action)
    q += " ORDER BY id DESC LIMIT ?"
    args.append(min(int(limit), 1000))
    out = []
    for r in conn.execute(q, args):
        d = dict(r)
        d["details"] = json.loads(d.pop("details_json") or "{}")
        out.append(d)
    return out


def _load_metrics() -> Optional[dict]:
    from engine import model_io
    return model_io.published_metrics()


def model_metrics(conn: sqlite3.Connection, user: dict) -> dict:
    require_role(user, "analyst")
    m = _load_metrics()
    if m is None:
        raise not_found("Aucune métrique : lancer scripts/train_v1.py.")
    reg = [dict(r) for r in conn.execute("SELECT version, path, status, approved_by, approved_at, metrics_json "
                                         "FROM model_registry ORDER BY status DESC")]
    conf_test = m["systemes"][m["production_system"]]["test"] if m.get("configuration") else None
    for r in reg:
        r["metrics"] = json.loads(r.pop("metrics_json") or "{}")
        if conf_test is not None and r["status"] == "production" and r["version"] == m["configuration"].get("version", r["version"]):
            # métriques de la configuration courante (garde-fous décidés par l'équipe), pas celles de l'entraînement
            r["metrics"] = {k: conf_test[k] for k in ("precision", "recall", "f1", "taux_fausses_alertes")}
            r["configuration"] = m["configuration"]["nom"]
    return {"metrics": m, "registry": reg}
