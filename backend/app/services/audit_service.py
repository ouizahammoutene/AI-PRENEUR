"""Journal d'audit (ajout seulement). Toujours appele DANS la transaction en cours."""
from __future__ import annotations

import json
import sqlite3

from .. import config


def log(conn: sqlite3.Connection, actor: str, action: str, entity_type: str,
        entity_id: str, details: dict | None = None, ts: str | None = None) -> None:
    conn.execute(
        "INSERT INTO audit_log (ts, actor, action, entity_type, entity_id, details_json) "
        "VALUES (?,?,?,?,?,?)",
        (ts or config.fmt(config.now()), actor, action, entity_type, str(entity_id),
         json.dumps(details or {}, ensure_ascii=False)),
    )
