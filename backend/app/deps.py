"""Dependances FastAPI : connexion SQLite par requete, utilisateur de la session."""
from __future__ import annotations

from typing import Iterator, Optional

from fastapi import Depends, Header

from . import db
from .services import auth_service


def get_conn() -> Iterator:
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


def _bearer(authorization: Optional[str]) -> Optional[str]:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def get_user(authorization: Optional[str] = Header(default=None), conn=Depends(get_conn)) -> dict:
    return auth_service.current_user(conn, _bearer(authorization))
