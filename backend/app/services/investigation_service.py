"""Investigation Center : traçabilité d'une transaction et graphe de relations.

Règle : rien n'est inventé. Chaque événement de la timeline et chaque arête du graphe vient d'une ligne
réellement enregistrée (table + colonnes citées). Un événement absent est affiché « non journalisé ».
Une relation n'est JAMAIS une preuve de fraude : elle oriente l'enquête.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Optional

from ..errors import ServiceError, not_found
from .analyst_service import _reasons
from .auth_service import require_role

MAX_NEIGHBOURS = 25
NOTE_GRAPHE = "Un lien n'est pas une preuve de fraude ; il oriente l'enquête."


def _ev(ts: Optional[str], label: str, source: str, details: Optional[dict] = None, recorded: bool = True) -> dict:
    return {"ts": ts, "label": label, "source": source, "details": details or {}, "enregistre": recorded}


def _missing(label: str, source: str) -> dict:
    return _ev(None, f"{label} : non journalisé", source, recorded=False)


def _audit(conn, action: str, entity_id) -> list[sqlite3.Row]:
    return conn.execute("SELECT id, ts, actor, details_json FROM audit_log WHERE action=? AND entity_id=? ORDER BY id",
                        (action, str(entity_id))).fetchall()


def timeline(conn: sqlite3.Connection, user: dict, payment_id: str) -> dict:
    require_role(user, "analyst")
    p = conn.execute("SELECT * FROM payments WHERE id=?", (payment_id,)).fetchone()
    if p is None:
        raise not_found("Paiement introuvable.")
    live = p["source"] == "live"
    steps = []

    # 1. Initiation
    ev = []
    req = conn.execute("SELECT * FROM payment_requests WHERE id=?", (p["request_id"],)).fetchone() if p["request_id"] else None
    if req is not None:
        created = _audit(conn, "PAYMENT_REQUEST_CREATED", req["id"])
        ev.append(_ev(req["created_at"], f"Demande de paiement créée par le commerçant {req['merchant_id']} "
                      f"({req['amount_centimes'] / 100:.2f} DZD, QR {req['qr_type']}, valable jusqu'à {req['expires_at'][11:19]})",
                      "payment_requests (created_at, merchant_id, amount_centimes, qr_type, expires_at)",
                      {"acteur": created[0]["actor"] if created else None, "audit_log": [r["id"] for r in created]}))
        views = _audit(conn, "PAYMENT_REQUEST_VIEWED", req["id"])
        ev += [_ev(v["ts"], f"QR consulté par {v['actor']}", f"audit_log #{v['id']} (PAYMENT_REQUEST_VIEWED)") for v in views] \
            or [_missing("Consultation du QR", "audit_log (PAYMENT_REQUEST_VIEWED)")]
        for v in _audit(conn, "REPLAY_REJECTED", req["id"]):
            ev.append(_ev(v["ts"], f"Réutilisation du QR refusée ({v['actor']})", f"audit_log #{v['id']} (REPLAY_REJECTED)"))
    elif live:
        ev.append(_missing("Demande de paiement", "payment_requests"))
    else:
        ev.append(_ev(None, "Historique synthétique initialisé : aucune demande de paiement (pas de QR) n'a été enregistrée",
                      "payments.source = 'seed_csv'", recorded=False))
    ev.append(_ev(p["created_at"], f"Confirmation par le client {p['payer_user_id']} chez {p['merchant_id']} "
                  f"depuis l'appareil {p['device_id'] or 'inconnu'}"
                  + (f", position {p['payer_lat']:.4f}, {p['payer_lon']:.4f}" if p["payer_lat"] is not None else ", position non partagée"),
                  "payments (created_at, payer_user_id, merchant_id, device_id, payer_lat, payer_lon)"))
    steps.append({"etape": "initiation", "titre": "Initiation", "evenements": ev})

    # 2. Analyse moteur
    ev = []
    if p["decision"] is None:
        ev.append(_ev(None, "Non scoré : l'historique synthétique n'est pas passé par le moteur", "payments.decision IS NULL", recorded=False))
    else:
        fl = json.loads(p["rule_floor"]) if p["rule_floor"] else None
        feats = json.loads(p["features_json"]) if p["features_json"] else None
        ev.append(_ev(p["created_at"], f"Modèle {p['model_version']} : probabilité brute "
                      + (f"{p['model_proba']:.4f}" if p["model_proba"] is not None else "non enregistrée"),
                      "payments.model_proba", recorded=p["model_proba"] is not None))
        ev.append(_ev(p["created_at"], "Garde-fous à l'origine du plancher : " + (", ".join(fl["garde_fous"]) or "aucun") if fl
                      else "Garde-fous à l'origine du plancher : non enregistrés",
                      "payments.rule_floor", {"seuils": {k: fl[k] for k in ("review_threshold", "block_threshold")}} if fl else None,
                      recorded=fl is not None))
        ev.append(_ev(p["created_at"], f"{len(feats)} features enregistrées au moment du scoring" if feats
                      else "Features au moment du scoring : non enregistrées", "payments.features_json",
                      {"features": feats} if feats else None, recorded=feats is not None))
        ev.append(_ev(p["created_at"], "Raisons : " + " · ".join(r["label"] for r in _reasons(p["reasons_json"])[:4]),
                      "payments.reasons_json"))
    steps.append({"etape": "analyse", "titre": "Analyse du moteur", "evenements": ev})

    # 3. Décision
    ev = []
    if p["decision"] is not None:
        dec = _audit(conn, "PAYMENT_DECIDED", p["id"])
        ev += [_ev(d["ts"], f"Décision {p['decision']} (score affiché {p['score']:.4f}), statut {p['status']}",
                   f"audit_log #{d['id']} (PAYMENT_DECIDED) ; payments (decision, score, status)") for d in dec] \
            or [_ev(p["created_at"], f"Décision {p['decision']}, statut {p['status']}", "payments (decision, status)"),
                _missing("Événement d'audit de la décision", "audit_log (PAYMENT_DECIDED)")]
        a = conn.execute("SELECT * FROM alerts WHERE payment_id=?", (p["id"],)).fetchone()
        if a is not None:
            ev.append(_ev(a["created_at"], f"Alerte #{a['id']} ouverte ({a['decision']}) : aucun argent déplacé", "alerts (id, decision, created_at)"))
        for r in _audit(conn, "PAYMENT_REJECTED_FUNDS", p["id"]):
            ev.append(_ev(r["ts"], "Refus pour solde insuffisant : aucun débit", f"audit_log #{r['id']} (PAYMENT_REJECTED_FUNDS)"))
        if p["status"] == "REJECTED_FUNDS" and not _audit(conn, "PAYMENT_REJECTED_FUNDS", p["id"]):
            ev.append(_missing("Audit du refus pour solde insuffisant (paiement antérieur à la v1.1)", "audit_log (PAYMENT_REJECTED_FUNDS)"))
        led = conn.execute("SELECT l.id, l.delta_centimes, l.created_at, w.account_id FROM ledger_entries l "
                           "JOIN wallets w ON w.id=l.wallet_id WHERE l.payment_id=? ORDER BY l.id", (p["id"],)).fetchall()
        for e in led:
            ev.append(_ev(e["created_at"], f"Écriture comptable {e['delta_centimes'] / 100:+.2f} DZD sur {e['account_id']} (simulée, aucun vrai virement)",
                          f"ledger_entries #{e['id']}"))
        if p["status"] == "SETTLED" and not led:
            ev.append(_missing("Écritures comptables", "ledger_entries"))
    else:
        ev.append(_ev(None, "Aucune décision : historique synthétique (statut importé « réglé », sans écriture comptable)",
                      "payments.status, ledger_entries", recorded=False))
    steps.append({"etape": "decision", "titre": "Décision et motif", "evenements": ev})

    # 4. Intervention humaine
    ev = []
    a = conn.execute("SELECT id FROM alerts WHERE payment_id=?", (p["id"],)).fetchone()
    if a is None:
        ev.append(_ev(None, "Pas d'alerte : aucune intervention humaine attendue", "alerts", recorded=False))
    else:
        verdicts = conn.execute("SELECT * FROM analyst_verdicts WHERE alert_id=? ORDER BY id", (a["id"],)).fetchall()
        for v in verdicts:
            ev.append(_ev(v["created_at"], f"Verdict {v['verdict']} par {v['analyst']}" + (" (SIMULÉ, script de démo)" if v["simulated"] else "")
                          + (f" — « {v['comment']} »" if v["comment"] else ""), f"analyst_verdicts #{v['id']}"))
        if not verdicts:
            ev.append(_ev(None, "En attente : aucun verdict d'analyste", "analyst_verdicts", recorded=False))
    steps.append({"etape": "humain", "titre": "Intervention humaine", "evenements": ev})
    return {"payment_id": p["id"], "source": p["source"], "steps": steps,
            "regle": "Événements reconstruits uniquement depuis les tables ; « non journalisé » = absent de la base."}


# ------------------------------------------------------------------ graphe de relations

def _node(nid: str, typ: str, label: str, center: bool = False, **extra) -> dict:
    return {"id": f"{typ}:{nid}", "type": typ, "ref": nid, "label": label, "center": center, **extra}


def _edge(a: str, b: str, typ: str, label: str, sql: str, count: int = 1) -> dict:
    return {"source": a, "target": b, "type": typ, "label": label, "sql": sql, "count": count}


def _alerts_of(conn, col: str, val: str) -> int:
    return conn.execute(f"SELECT COUNT(*) FROM alerts a JOIN payments p ON p.id=a.payment_id WHERE p.{col}=?", (val,)).fetchone()[0]


def graph(conn: sqlite3.Connection, user: dict, typ: str, ref: str, limit: int = MAX_NEIGHBOURS) -> dict:
    require_role(user, "analyst")
    limit = max(1, min(int(limit), MAX_NEIGHBOURS))
    nodes: dict[str, dict] = {}
    edges: list[dict] = []
    notes: list[str] = []
    total = 0

    def add(n):
        nodes.setdefault(n["id"], n)

    if typ == "payer":
        u = conn.execute("SELECT id, display_name FROM users WHERE id=? AND role='payer'", (ref,)).fetchone()
        if u is None:
            raise not_found("Client introuvable.")
        c = _node(ref, "payer", ref, True, alertes=_alerts_of(conn, "payer_user_id", ref))
        add(c)
        devs = conn.execute("SELECT device_id, COUNT(*) n FROM payments WHERE payer_user_id=? AND device_id IS NOT NULL "
                            "GROUP BY device_id ORDER BY n DESC", (ref,)).fetchall()
        mers = conn.execute("SELECT p.merchant_id, m.name, COUNT(*) n FROM payments p JOIN merchants m ON m.id=p.merchant_id "
                            "WHERE p.payer_user_id=? GROUP BY p.merchant_id ORDER BY n DESC", (ref,)).fetchall()
        total = len(devs) + len(mers)
        for d in devs[: max(1, limit // 4)]:
            add(_node(d["device_id"], "device", d["device_id"]))
            edges.append(_edge(c["id"], f"device:{d['device_id']}", "uses_device", f"a utilisé l'appareil ({d['n']} paiements)",
                               "payments.payer_user_id = ? GROUP BY device_id", d["n"]))
            others = conn.execute("SELECT DISTINCT payer_user_id FROM payments WHERE device_id=? AND payer_user_id<>?",
                                  (d["device_id"], ref)).fetchall()
            for o in others:
                add(_node(o[0], "payer", o[0]))
                edges.append(_edge(f"payer:{o[0]}", f"device:{d['device_id']}", "shares_device", "partage cet appareil",
                                   "payments.device_id = ? AND payer_user_id <> ?"))
        if not any(e["type"] == "shares_device" for e in edges):
            notes.append("Aucun appareil partagé avec un autre payeur (aucune ligne de payments ne relie ces appareils à un autre client).")
        room = limit - (len(nodes) - 1)
        for mm in mers[:max(0, room)]:
            add(_node(mm["merchant_id"], "merchant", mm["name"], alertes=_alerts_of(conn, "merchant_id", mm["merchant_id"])))
            edges.append(_edge(c["id"], f"merchant:{mm['merchant_id']}", "paid", f"a payé ({mm['n']} paiements)",
                               "payments.payer_user_id = ? GROUP BY merchant_id", mm["n"]))
    elif typ == "merchant":
        m = conn.execute("SELECT * FROM merchants WHERE id=?", (ref,)).fetchone()
        if m is None:
            raise not_found("Commerçant introuvable.")
        c = _node(ref, "merchant", m["name"], True, alertes=_alerts_of(conn, "merchant_id", ref))
        add(c)
        add(_node(m["account_id"], "account", m["account_id"]))
        edges.append(_edge(c["id"], f"account:{m['account_id']}", "has_account", "a pour compte enregistré", "merchants.account_id"))
        other = conn.execute("SELECT beneficiary_account_id a, COUNT(*) n FROM payments WHERE merchant_id=? AND beneficiary_account_id IS NOT NULL "
                             "AND beneficiary_account_id<>? GROUP BY a ORDER BY n DESC", (ref, m["account_id"])).fetchall()
        for o in other[:5]:
            add(_node(o["a"], "account", o["a"]))
            edges.append(_edge(c["id"], f"account:{o['a']}", "qr_other_account", f"QR vers un autre compte ({o['n']} paiements)",
                               "payments.merchant_id = ? AND beneficiary_account_id <> merchants.account_id", o["n"]))
        if not other:
            notes.append("Aucun paiement de ce commerçant vers un compte différent de son compte enregistré.")
        payers = conn.execute("SELECT payer_user_id, COUNT(*) n FROM payments WHERE merchant_id=? GROUP BY payer_user_id ORDER BY n DESC",
                              (ref,)).fetchall()
        total = len(payers) + len(other) + 1
        notes.append(f"Fan-in : {len(payers)} payeurs distincts au total vers ce commerçant.")
        for pp in payers[: max(0, limit - (len(nodes) - 1))]:
            add(_node(pp["payer_user_id"], "payer", pp["payer_user_id"]))
            edges.append(_edge(f"payer:{pp['payer_user_id']}", c["id"], "paid", f"a payé ({pp['n']} paiements)",
                               "payments.merchant_id = ? GROUP BY payer_user_id", pp["n"]))
    elif typ == "device":
        rows = conn.execute("SELECT payer_user_id, COUNT(*) n FROM payments WHERE device_id=? GROUP BY payer_user_id ORDER BY n DESC",
                            (ref,)).fetchall()
        if not rows:
            raise not_found("Appareil introuvable dans les paiements.")
        c = _node(ref, "device", ref, True, alertes=_alerts_of(conn, "device_id", ref))
        add(c)
        for r in rows[:limit]:
            add(_node(r["payer_user_id"], "payer", r["payer_user_id"]))
            edges.append(_edge(f"payer:{r['payer_user_id']}", c["id"], "uses_device", f"a utilisé l'appareil ({r['n']} paiements)",
                               "payments.device_id = ? GROUP BY payer_user_id", r["n"]))
        total = len(rows)
        if len(rows) == 1:
            notes.append("Aucun appareil partagé : cet appareil n'est lié qu'à un seul payeur.")
    elif typ == "account":
        owner = conn.execute("SELECT id, name FROM merchants WHERE account_id=?", (ref,)).fetchone()
        to = conn.execute("SELECT p.merchant_id, m.name, COUNT(*) n FROM payments p JOIN merchants m ON m.id=p.merchant_id "
                          "WHERE p.beneficiary_account_id=? AND m.account_id<>? GROUP BY p.merchant_id ORDER BY n DESC", (ref, ref)).fetchall()
        if owner is None and not to:
            raise not_found("Compte introuvable.")
        c = _node(ref, "account", ref, True)
        add(c)
        if owner is not None:
            add(_node(owner["id"], "merchant", owner["name"]))
            edges.append(_edge(f"merchant:{owner['id']}", c["id"], "has_account", "a pour compte enregistré", "merchants.account_id = ?"))
        for t in to[: limit - 1]:
            add(_node(t["merchant_id"], "merchant", t["name"]))
            edges.append(_edge(f"merchant:{t['merchant_id']}", c["id"], "qr_other_account", f"QR de ce commerçant vers ce compte ({t['n']})",
                               "payments.beneficiary_account_id = ? AND merchants.account_id <> ?", t["n"]))
        total = len(to) + (1 if owner else 0)
        if owner is None:
            notes.append("Ce compte n'est le compte enregistré d'aucun commerçant de la base (merchants.account_id).")
        if not to:
            notes.append("Aucun paiement d'un autre commerçant vers ce compte.")
    elif typ == "payment":
        p = conn.execute("SELECT p.*, m.name, m.account_id AS m_account FROM payments p JOIN merchants m ON m.id=p.merchant_id WHERE p.id=?",
                         (ref,)).fetchone()
        if p is None:
            raise not_found("Paiement introuvable.")
        a = conn.execute("SELECT id, decision FROM alerts WHERE payment_id=?", (ref,)).fetchone()
        c = _node(ref, "payment", ref, True, decision=p["decision"], alerte=a["id"] if a else None)
        add(c)
        add(_node(p["payer_user_id"], "payer", p["payer_user_id"]))
        edges.append(_edge(f"payer:{p['payer_user_id']}", c["id"], "initiated", "a initié", "payments.payer_user_id"))
        add(_node(p["merchant_id"], "merchant", p["name"]))
        edges.append(_edge(c["id"], f"merchant:{p['merchant_id']}", "to_merchant", "chez le commerçant", "payments.merchant_id"))
        if p["device_id"]:
            add(_node(p["device_id"], "device", p["device_id"]))
            edges.append(_edge(f"payer:{p['payer_user_id']}", f"device:{p['device_id']}", "uses_device", "depuis l'appareil", "payments.device_id"))
        if p["beneficiary_account_id"]:
            add(_node(p["beneficiary_account_id"], "account", p["beneficiary_account_id"]))
            same = p["beneficiary_account_id"] == p["m_account"]
            edges.append(_edge(c["id"], f"account:{p['beneficiary_account_id']}", "beneficiary",
                               "bénéficiaire = compte du commerçant" if same else "bénéficiaire ≠ compte du commerçant", "payments.beneficiary_account_id"))
        # autres alertes qui partagent une entité (payeur, appareil, commerçant)
        shared = conn.execute(
            "SELECT p2.id, a2.id AS alert_id, a2.decision, "
            "CASE WHEN p2.payer_user_id=? THEN 'payeur' WHEN p2.device_id=? THEN 'appareil' ELSE 'commerçant' END AS via "
            "FROM alerts a2 JOIN payments p2 ON p2.id=a2.payment_id WHERE p2.id<>? AND "
            "(p2.payer_user_id=? OR (p2.device_id IS NOT NULL AND p2.device_id=?) OR p2.merchant_id=?) "
            "ORDER BY a2.created_at DESC", (p["payer_user_id"], p["device_id"], ref, p["payer_user_id"], p["device_id"], p["merchant_id"])).fetchall()
        total = len(nodes) - 1 + len(shared)
        anchor = {"payeur": f"payer:{p['payer_user_id']}", "appareil": f"device:{p['device_id']}", "commerçant": f"merchant:{p['merchant_id']}"}
        for s in shared[: max(0, limit - (len(nodes) - 1))]:
            add(_node(s["id"], "payment", s["id"], decision=s["decision"], alerte=s["alert_id"]))
            edges.append(_edge(anchor[s["via"]], f"payment:{s['id']}", "shares_entity", f"autre alerte, même {s['via']}",
                               "alerts JOIN payments ON même payer_user_id / device_id / merchant_id"))
        if not shared:
            notes.append("Aucune autre alerte ne partage le payeur, l'appareil ou le commerçant.")
    else:
        raise ServiceError(422, "BAD_ENTITY", "Type : payer, merchant, device, account ou payment.")
    shown = len(nodes) - 1
    return {"center": f"{typ}:{ref}", "nodes": list(nodes.values()), "edges": edges, "notes": notes,
            "voisins_affiches": shown, "voisins_total": max(total, shown), "limite": limit,
            "tronque": max(total, shown) > shown, "avertissement": NOTE_GRAPHE}


def search_entities(conn: sqlite3.Connection, user: dict, q: str, limit: int = 15) -> list[dict]:
    require_role(user, "analyst")
    q = (q or "").strip()
    if len(q) < 2:
        return []
    like = f"%{q}%"
    out = [{"type": "payer", "ref": r[0], "label": f"Client {r[0]}"} for r in
           conn.execute("SELECT id FROM users WHERE role='payer' AND id LIKE ? ORDER BY id LIMIT ?", (like, limit))]
    out += [{"type": "merchant", "ref": r[0], "label": f"{r[1]} ({r[0]})"} for r in
            conn.execute("SELECT id, name FROM merchants WHERE id LIKE ? OR name LIKE ? ORDER BY id LIMIT ?", (like, like, limit))]
    out += [{"type": "account", "ref": r[0], "label": f"Compte {r[0]}"} for r in
            conn.execute("SELECT account_id FROM merchants WHERE account_id LIKE ? ORDER BY account_id LIMIT ?", (like, limit))]
    out += [{"type": "device", "ref": r[0], "label": f"Appareil {r[0]}"} for r in
            conn.execute("SELECT DISTINCT id FROM devices WHERE id LIKE ? ORDER BY id LIMIT ?", (like, limit))]
    out += [{"type": "payment", "ref": r[0], "label": f"Paiement {r[0]}"} for r in
            conn.execute("SELECT id FROM payments WHERE id LIKE ? ORDER BY created_at DESC LIMIT ?", (like, limit))]
    return out[: limit * 2]
