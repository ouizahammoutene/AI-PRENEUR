"""Connexion de DEMO (choix d'un compte, sans mot de passe) et controle de role.

Ce n'est PAS une authentification reelle : c'est explicite dans l'interface.
"""
from __future__ import annotations

import secrets
import sqlite3
from datetime import datetime, timedelta
from typing import Optional

from .. import config, db
from ..errors import ServiceError, forbidden, not_found, unauthorized
from . import audit_service


def list_demo_accounts(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT d.user_id, d.label, d.description, u.role, u.display_name "
        "FROM demo_accounts d JOIN users u ON u.id = d.user_id ORDER BY d.sort_order"
    ).fetchall()
    return [dict(r) for r in rows]


def demo_login(conn: sqlite3.Connection, user_id: str, now: Optional[datetime] = None) -> dict:
    now = now or config.now()
    with db.immediate(conn):
        user = conn.execute("SELECT id, role, display_name FROM users WHERE id=?", (user_id,)).fetchone()
        if user is None:
            raise not_found("Compte inconnu.")
        token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?,?,?,?)",
            (token, user_id, config.fmt(now), config.fmt(now + timedelta(seconds=config.SESSION_TTL_S))),
        )
        audit_service.log(conn, user_id, "DEMO_LOGIN", "user", user_id, ts=config.fmt(now))
    return {"session_token": token, "user_id": user["id"], "role": user["role"],
            "display_name": user["display_name"]}


def current_user(conn: sqlite3.Connection, token: Optional[str], now: Optional[datetime] = None) -> dict:
    if not token:
        raise unauthorized()
    now_s = config.fmt(now or config.now())
    row = conn.execute(
        "SELECT u.id, u.role, u.display_name, u.home_wilaya FROM sessions s "
        "JOIN users u ON u.id = s.user_id WHERE s.token=? AND s.expires_at > ?",
        (token, now_s),
    ).fetchone()
    if row is None:
        raise unauthorized()
    return dict(row)


def require_role(user: dict, *roles: str) -> dict:
    if user["role"] not in roles:
        raise forbidden()
    return user


def me(conn: sqlite3.Connection, user: dict) -> dict:
    wallet = conn.execute(
        "SELECT account_id, balance_centimes FROM wallets WHERE owner_user_id=?", (user["id"],)
    ).fetchone()
    out = dict(user)
    out["wallet"] = dict(wallet) if wallet else None
    if user["role"] == "merchant":
        m = conn.execute("SELECT id, name, category, wilaya FROM merchants WHERE user_id=?",
                         (user["id"],)).fetchone()
        out["merchant"] = dict(m) if m else None
    if user["role"] == "payer":
        # Pour le simulateur de signaux (démo) : appareil le plus utilisé, dernière position connue.
        d = conn.execute("SELECT device_id, device_os, COUNT(*) AS n FROM payments WHERE payer_user_id=? "
                         "AND device_id IS NOT NULL GROUP BY device_id, device_os ORDER BY n DESC LIMIT 1",
                         (user["id"],)).fetchone()
        out["usual_device"] = {"device_id": d["device_id"], "device_os": d["device_os"]} if d else None
        loc = conn.execute("SELECT payer_lat, payer_lon FROM payments WHERE payer_user_id=? AND payer_lat IS NOT NULL "
                           "ORDER BY created_at DESC LIMIT 1", (user["id"],)).fetchone()
        out["last_location"] = {"lat": loc[0], "lon": loc[1]} if loc else None
    return out


__all__ = ["ServiceError", "list_demo_accounts", "demo_login", "current_user", "require_role", "me"]
