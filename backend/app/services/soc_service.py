"""Security Operations Center : indicateurs, flux, alertes prioritaires, analyses de risque.

Lecture seule. Trois origines toujours SÉPARÉES, jamais additionnées dans un même chiffre :
- « live »       : paiements réels de la démo (payments.source='live'), scorés par le moteur ;
- « historique » : historique synthétique initialisé (source='seed_csv'), NON scoré (aucune décision) ;
- « simulation » : simulations de démo (audit_log, action DEMO_SIMULATION), hors de tout indicateur live.
Les métriques du modèle (jeu de test, fichiers) ne sont PAS servies ici.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import timedelta
from typing import Optional

from .. import config
from ..errors import ServiceError
from .analyst_service import _LATEST_SIM, _LATEST_VERDICT, _reasons
from .auth_service import require_role

PERIODES = {"1h": timedelta(hours=1), "24h": timedelta(hours=24), "7j": timedelta(days=7), "tout": None}
NOTE_FLUX = "Actualisation périodique (interrogation toutes les quelques secondes), pas du streaming."


def _since(periode: str) -> Optional[str]:
    if periode not in PERIODES:
        raise ServiceError(422, "BAD_PERIOD", f"Période inconnue ({', '.join(PERIODES)}).")
    d = PERIODES[periode]
    return None if d is None else config.fmt(config.now() - d)


def overview(conn: sqlite3.Connection, user: dict, periode: str = "tout") -> dict:
    require_role(user, "analyst")
    since = _since(periode)
    cond, args = ("AND p.created_at >= ?", (since,)) if since else ("", ())
    live = {"volume": 0, "montant_centimes": 0, "AUTHORIZE": 0, "REVIEW": 0, "BLOCK": 0, "solde_insuffisant": 0}
    for r in conn.execute(f"SELECT decision, status, COUNT(*) n, SUM(amount_centimes) amt FROM payments p "
                          f"WHERE source='live' {cond} GROUP BY decision, status", args):
        live["volume"] += r["n"]
        live["montant_centimes"] += r["amt"] or 0
        live[r["decision"]] += r["n"]
        if r["status"] == "REJECTED_FUNDS":
            live["solde_insuffisant"] += r["n"]
    hist = conn.execute(f"SELECT COUNT(*) n, COALESCE(SUM(amount_centimes),0) amt, MIN(created_at) d0, MAX(created_at) d1 "
                        f"FROM payments p WHERE source='seed_csv' {cond}", args).fetchone()
    alerts = {"ouvertes": 0, "fermees": 0}
    verd = {"humain": {"fraudes_confirmees": 0, "fausses_alertes": 0, "en_attente": 0},
            "simule": {"fraudes_confirmees": 0, "fausses_alertes": 0}}
    for r in conn.execute(f"SELECT a.status, {_LATEST_VERDICT} AS v, {_LATEST_SIM} AS sim FROM alerts a "
                          f"JOIN payments p ON p.id=a.payment_id WHERE 1=1 {cond}", args):
        alerts["ouvertes" if r["status"] == "OPEN" else "fermees"] += 1
        b = ("en_attente" if r["v"] in (None, "TRANSFERRED") else
             "fraudes_confirmees" if r["v"] == "CONFIRMED_FRAUD" else "fausses_alertes")
        (verd["simule"] if r["sim"] == 1 and b != "en_attente" else verd["humain"])[b] += 1
    sim_cond, sim_args = ("AND ts >= ?", (since,)) if since else ("", ())
    n_sim = conn.execute(f"SELECT COUNT(*) FROM audit_log WHERE action='DEMO_SIMULATION' {sim_cond}", sim_args).fetchone()[0]
    return {
        "periode": periode,
        "live": live,
        "historique_synthetique": {"volume": hist["n"], "montant_centimes": hist["amt"], "debut": hist["d0"], "fin": hist["d1"],
                                   "note": "Historique synthétique initialisé : non scoré par le moteur, aucune décision."},
        "alertes_live": alerts,
        "verdicts": verd,
        "simulations": {"nombre": n_sim, "note": "Simulations de démo : comptées à part, dans aucun indicateur live."},
        "note": "Indicateurs calculés depuis la base de démo. Les métriques du modèle (jeu de test) sont dans Model Performance.",
    }


def _payment_item(r, kind: str) -> dict:
    return {"kind": kind, "id": r["id"], "created_at": r["created_at"], "payer_user_id": r["payer_user_id"],
            "merchant_id": r["merchant_id"], "merchant_name": r["merchant_name"], "amount_centimes": r["amount_centimes"],
            "decision": r["decision"], "status": r["status"], "score": r["score"], "alert_id": r["alert_id"]}


_PAY_SQL = ("SELECT p.id, p.created_at, p.payer_user_id, p.merchant_id, m.name AS merchant_name, p.amount_centimes, "
            "p.decision, p.status, p.score, a.id AS alert_id FROM payments p JOIN merchants m ON m.id=p.merchant_id "
            "LEFT JOIN alerts a ON a.payment_id=p.id ")


def feed(conn: sqlite3.Connection, user: dict, since: Optional[str] = None, limit: int = 40) -> dict:
    """Flux : live + simulations (badge), plus, au premier appel, quelques lignes d'historique synthétique
    (marquées « historique »). `since` = curseur renvoyé par l'appel précédent (horodatage strict)."""
    require_role(user, "analyst")
    limit = max(1, min(int(limit), 200))
    if since is not None:
        try:
            config.parse(since)
        except ValueError as e:
            raise ServiceError(422, "BAD_CURSOR", "Curseur invalide.") from e
    cond, args = ("WHERE p.source='live' AND p.created_at > ?", (since,)) if since else ("WHERE p.source='live'", ())
    items = [_payment_item(r, "live") for r in conn.execute(
        _PAY_SQL + cond + " ORDER BY p.created_at DESC, p.id DESC LIMIT ?", (*args, limit))]
    scond, sargs = ("AND ts > ?", (since,)) if since else ("", ())
    for r in conn.execute(f"SELECT entity_id, ts, actor, details_json FROM audit_log WHERE action='DEMO_SIMULATION' {scond} "
                          f"ORDER BY ts DESC LIMIT ?", (*sargs, limit)):
        d = json.loads(r["details_json"] or "{}")
        items.append({"kind": "simulation", "id": r["entity_id"], "created_at": r["ts"], "payer_user_id": r["actor"],
                      "merchant_id": d.get("merchant_id"), "merchant_name": None, "amount_centimes": d.get("amount_centimes"),
                      "decision": d.get("decision"), "status": None, "score": d.get("score"), "alert_id": None,
                      "simulation": d.get("simulation")})
    if since is None:
        items += [_payment_item(r, "historique") for r in conn.execute(
            _PAY_SQL + "WHERE p.source='seed_csv' ORDER BY p.created_at DESC LIMIT 10")]
    items.sort(key=lambda x: x["created_at"], reverse=True)
    cursor = max([x["created_at"] for x in items if x["kind"] != "historique"], default=since)
    return {"items": items[:limit + 10], "cursor": cursor, "mode": NOTE_FLUX}


SEV = "CASE a.decision WHEN 'BLOCK' THEN 0 ELSE 1 END"


def priority_alerts(conn: sqlite3.Connection, user: dict, statut: str = "OPEN", niveau: Optional[str] = None,
                    periode: str = "tout", limit: int = 50) -> list[dict]:
    """Alertes triées : sévérité (BLOCK puis REVIEW), puis score affiché décroissant, puis récence."""
    require_role(user, "analyst")
    if statut not in ("OPEN", "CLOSED", "tous"):
        raise ServiceError(422, "BAD_STATUS", "Statut : OPEN, CLOSED ou tous.")
    if niveau not in (None, "BLOCK", "REVIEW"):
        raise ServiceError(422, "BAD_LEVEL", "Niveau : BLOCK ou REVIEW.")
    where, args = ["1=1"], []
    if statut != "tous":
        where.append("a.status=?"); args.append(statut)  # noqa: E702
    if niveau:
        where.append("a.decision=?"); args.append(niveau)  # noqa: E702
    since = _since(periode)
    if since:
        where.append("a.created_at >= ?"); args.append(since)  # noqa: E702
    rows = conn.execute(
        f"SELECT a.id AS alert_id, a.decision, a.status AS alert_status, a.created_at, p.id AS payment_id, p.payer_user_id, "
        f"p.merchant_id, m.name AS merchant_name, p.amount_centimes, p.score, p.model_proba, p.reasons_json, "
        f"{_LATEST_VERDICT} AS verdict FROM alerts a JOIN payments p ON p.id=a.payment_id JOIN merchants m ON m.id=p.merchant_id "
        f"WHERE {' AND '.join(where)} ORDER BY {SEV}, p.score DESC, a.created_at DESC, a.id DESC LIMIT ?",
        (*args, max(1, min(int(limit), 500)))).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["reasons"] = _reasons(d.pop("reasons_json"))
        out.append(d)
    return out


def analytics(conn: sqlite3.Connection, user: dict) -> dict:
    """Chaque série répond à une question précise ; live et historique ne sont jamais fusionnés."""
    require_role(user, "analyst")
    by_hour = [dict(r) for r in conn.execute(
        "SELECT substr(created_at,1,13) AS heure, SUM(decision='AUTHORIZE') AS AUTHORIZE, SUM(decision='REVIEW') AS REVIEW, "
        "SUM(decision='BLOCK') AS BLOCK FROM payments WHERE source='live' GROUP BY heure ORDER BY heure")]
    codes: dict[str, int] = {}
    n_alerts = 0
    for r in conn.execute("SELECT p.reasons_json FROM alerts a JOIN payments p ON p.id=a.payment_id"):
        n_alerts += 1
        for c in {x.get("code", "") for x in _reasons(r["reasons_json"])}:
            if c.startswith(("RULE_", "SIGNAL_")):
                codes[c] = codes.get(c, 0) + 1
    by_cat = [dict(r) for r in conn.execute(
        "SELECT m.category AS categorie, COUNT(*) AS paiements, SUM(p.decision<>'AUTHORIZE') AS alertes "
        "FROM payments p JOIN merchants m ON m.id=p.merchant_id WHERE p.source='live' GROUP BY m.category ORDER BY alertes DESC")]
    hist_day = [dict(r) for r in conn.execute(
        "SELECT substr(created_at,1,10) AS jour, COUNT(*) AS paiements, SUM(amount_centimes) AS montant_centimes "
        "FROM payments WHERE source='seed_csv' GROUP BY jour ORDER BY jour")]
    buckets = [(0, 1_000), (1_000, 5_000), (5_000, 20_000), (20_000, 100_000), (100_000, None)]
    hist_amt = []
    for lo, hi in buckets:
        q = "SELECT COUNT(*) FROM payments WHERE source='seed_csv' AND amount_centimes >= ?" + (" AND amount_centimes < ?" if hi else "")
        hist_amt.append({"tranche_dzd": f"{lo:,}–{hi:,}".replace(",", " ") if hi else f"≥ {lo:,}".replace(",", " "),
                         "paiements": conn.execute(q, (lo * 100, hi * 100) if hi else (lo * 100,)).fetchone()[0]})
    return {
        "live_decisions_par_heure": {"question": "Comment évoluent les décisions du moteur pendant la démo ?", "series": by_hour},
        "live_regles_sur_alertes": {"question": "Quelles règles ou signaux sont présents sur les alertes live ?",
                                    "alertes": n_alerts, "series": [{"code": k, "alertes": v} for k, v in
                                                                     sorted(codes.items(), key=lambda kv: -kv[1])]},
        "live_par_categorie": {"question": "Quelles catégories de commerce concentrent les alertes live ?", "series": by_cat},
        "historique_par_jour": {"question": "Quel volume l'historique synthétique contient-il par jour ?",
                                "note": "Historique synthétique initialisé, non scoré.", "series": hist_day},
        "historique_montants": {"question": "Comment se répartissent les montants de l'historique synthétique ?",
                                "note": "Historique synthétique initialisé, non scoré.", "series": hist_amt},
    }
