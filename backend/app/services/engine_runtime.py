"""Pont application <-> moteur.

`build_state` lit l'état PASSÉ en base, dans la transaction de confirmation en cours (même
connexion, après BEGIN IMMEDIATE), au format défini par engine/feature_state.py :
uniquement des paiements STRICTEMENT antérieurs à `now`, tous statuts confondus, aucun label.
Un test vérifie qu'il produit exactement les mêmes features que le pipeline hors ligne.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from typing import Optional

from engine.api import score_transaction
from engine.contract import ScoreResult, Transaction
from engine.feature_state import RECENT_WINDOW, amount_log

from .. import config


def _dt(s: Optional[str]) -> Optional[datetime]:
    return None if s is None else datetime.fromisoformat(s)


def build_state(conn: sqlite3.Connection, payer_id: str, merchant_id: str, now_s: str,
                device_id: Optional[str] = None) -> dict:
    now = datetime.fromisoformat(now_s)
    cut_s = config.fmt(now - RECENT_WINDOW)
    amounts = [r[0] for r in conn.execute(
        "SELECT amount_centimes FROM payments WHERE payer_user_id=? AND created_at < ? ORDER BY created_at, id",
        (payer_id, now_s))]
    logs = [amount_log(a) for a in amounts]
    acc = conn.execute("SELECT created_at FROM users WHERE id=?", (payer_id,)).fetchone()
    recent = conn.execute(
        "SELECT created_at, amount_centimes, device_id, merchant_id FROM payments "
        "WHERE payer_user_id=? AND created_at > ? AND created_at < ? ORDER BY created_at, id",
        (payer_id, cut_s, now_s)).fetchall()
    last = conn.execute(
        "SELECT created_at, payer_lat, payer_lon FROM payments WHERE payer_user_id=? AND created_at < ? "
        "AND payer_lat IS NOT NULL AND payer_lon IS NOT NULL ORDER BY created_at DESC, id DESC LIMIT 1",
        (payer_id, now_s)).fetchone()
    dev = (conn.execute("SELECT MIN(created_at), COUNT(*) FROM payments WHERE payer_user_id=? AND device_id=? "
                        "AND created_at < ?", (payer_id, device_id, now_s)).fetchone()
           if device_id else (None, 0))
    pm = conn.execute("SELECT COUNT(*) FROM payments WHERE payer_user_id=? AND merchant_id=? AND created_at < ?",
                      (payer_id, merchant_id, now_s)).fetchone()[0]
    m_created = conn.execute("SELECT u.created_at FROM merchants m JOIN users u ON u.id = m.user_id WHERE m.id=?",
                             (merchant_id,)).fetchone()
    m_agg = conn.execute("SELECT COUNT(*), MIN(created_at) FROM payments WHERE merchant_id=? AND created_at < ?",
                         (merchant_id, now_s)).fetchone()
    m_recent = conn.execute(
        "SELECT created_at, payer_user_id FROM payments WHERE merchant_id=? AND created_at > ? AND created_at < ? "
        "ORDER BY created_at, id", (merchant_id, cut_s, now_s)).fetchall()
    return {
        "payer": {"n": len(logs), "log_sum": float(sum(logs)), "log_sq": float(sum(x * x for x in logs)),
                  "account_created_at": _dt(acc[0]) if acc else None},
        "payer_recent": [(_dt(r[0]), r[1], r[2], r[3]) for r in recent],
        "last": None if last is None else {"ts": _dt(last[0]), "lat": last[1], "lon": last[2]},
        "device": {"first_seen": _dt(dev[0]), "n": int(dev[1])},
        "payer_merchant_n": int(pm),
        "merchant": {"created_at": _dt(m_created[0]) if m_created else None, "n": int(m_agg[0]),
                     "first_ts": _dt(m_agg[1])},
        "merchant_recent": [(_dt(r[0]), r[1]) for r in m_recent],
    }


def score(tx: Transaction, state: dict) -> ScoreResult:
    return score_transaction(tx, state=state)


__all__ = ["build_state", "score", "timedelta"]
