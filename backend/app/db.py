"""Acces SQL unique de l'application : sqlite3 standard (pas de SQLAlchemy).

- connexion avec isolation_level=None : le driver ne fait AUCUNE transaction implicite ;
- chaque ecriture metier passe par `immediate(conn)` : BEGIN IMMEDIATE ... COMMIT/ROLLBACK
  explicites. BEGIN IMMEDIATE prend le verrou d'ecriture des le debut : deux confirmations
  concurrentes du meme jeton sont serialisees par SQLite.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    role TEXT NOT NULL CHECK (role IN ('payer','merchant','analyst')),
    display_name TEXT NOT NULL,
    home_wilaya TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS merchants (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    wilaya TEXT,
    lat REAL,
    lon REAL,
    account_id TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS wallets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_user_id TEXT NOT NULL REFERENCES users(id),
    account_id TEXT NOT NULL UNIQUE,
    balance_centimes INTEGER NOT NULL CHECK (balance_centimes >= 0 AND typeof(balance_centimes) = 'integer'),
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS devices (
    id TEXT NOT NULL,
    user_id TEXT NOT NULL REFERENCES users(id),
    os TEXT,
    first_seen_at TEXT NOT NULL,
    PRIMARY KEY (id, user_id)
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS payment_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token TEXT NOT NULL UNIQUE,
    merchant_id TEXT NOT NULL REFERENCES merchants(id),
    amount_centimes INTEGER NOT NULL CHECK (amount_centimes > 0 AND typeof(amount_centimes) = 'integer'),
    beneficiary_account_id TEXT NOT NULL,
    qr_type TEXT NOT NULL DEFAULT 'dynamic' CHECK (qr_type IN ('static','dynamic')),
    status TEXT NOT NULL CHECK (status IN ('PENDING','USED','EXPIRED','CANCELLED')),
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT
);
CREATE TABLE IF NOT EXISTS payments (
    id TEXT PRIMARY KEY,
    request_id INTEGER UNIQUE REFERENCES payment_requests(id),
    payer_user_id TEXT NOT NULL REFERENCES users(id),
    merchant_id TEXT NOT NULL REFERENCES merchants(id),
    amount_centimes INTEGER NOT NULL CHECK (amount_centimes > 0 AND typeof(amount_centimes) = 'integer'),
    qr_type TEXT,
    qr_age_s REAL,
    beneficiary_account_id TEXT,
    idempotency_key TEXT,
    device_id TEXT,
    device_os TEXT,
    payer_lat REAL,
    payer_lon REAL,
    created_at TEXT NOT NULL,
    score REAL,
    decision TEXT CHECK (decision IN ('AUTHORIZE','REVIEW','BLOCK')),
    model_version TEXT,
    reasons_json TEXT,
    status TEXT NOT NULL CHECK (status IN ('SETTLED','HELD_REVIEW','BLOCKED','REJECTED_FUNDS')),
    source TEXT NOT NULL CHECK (source IN ('seed_csv','live')),
    response_json TEXT,
    UNIQUE (payer_user_id, idempotency_key)
);
CREATE INDEX IF NOT EXISTS ix_payments_payer_time ON payments(payer_user_id, created_at);
CREATE INDEX IF NOT EXISTS ix_payments_merchant_time ON payments(merchant_id, created_at);
CREATE TABLE IF NOT EXISTS ledger_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    payment_id TEXT NOT NULL REFERENCES payments(id),
    wallet_id INTEGER NOT NULL REFERENCES wallets(id),
    delta_centimes INTEGER NOT NULL CHECK (typeof(delta_centimes) = 'integer'),
    balance_after_centimes INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ledger_wallet ON ledger_entries(wallet_id, id);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    payment_id TEXT NOT NULL UNIQUE REFERENCES payments(id),
    decision TEXT NOT NULL CHECK (decision IN ('REVIEW','BLOCK')),
    status TEXT NOT NULL CHECK (status IN ('OPEN','CLOSED')),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS analyst_verdicts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_id INTEGER NOT NULL REFERENCES alerts(id),
    verdict TEXT NOT NULL CHECK (verdict IN ('CONFIRMED_FRAUD','LEGITIMATE','TRANSFERRED')),
    analyst TEXT NOT NULL,
    comment TEXT NOT NULL DEFAULT '',
    simulated INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    details_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS model_registry (
    version TEXT PRIMARY KEY,
    path TEXT NOT NULL,
    metrics_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL CHECK (status IN ('candidate','production')),
    approved_by TEXT,
    approved_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_one_production_model
    ON model_registry(status) WHERE status = 'production';
CREATE TABLE IF NOT EXISTS lab_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,
    scenario TEXT NOT NULL,
    candidate_json TEXT,
    report_json TEXT NOT NULL,
    gate_json TEXT,
    promoted_version TEXT
);
CREATE TABLE IF NOT EXISTS demo_accounts (
    user_id TEXT PRIMARY KEY REFERENCES users(id),
    label TEXT NOT NULL,
    description TEXT NOT NULL,
    sort_order INTEGER NOT NULL
);
"""


def connect(path: Optional[Path | str] = None) -> sqlite3.Connection:
    """Nouvelle connexion (une par requete / par thread)."""
    conn = sqlite3.connect(
        str(path or config.DB_PATH),
        isolation_level=None,          # pas de transaction implicite du driver
        timeout=15.0,                  # attente du verrou d'ecriture
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    conn.execute("PRAGMA journal_mode = WAL")
    key = str(path or config.DB_PATH)
    if key not in _MIGRATED:      # une fois par base et par processus
        migrate(conn)
        _MIGRATED.add(key)
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    migrate(conn)


# Colonnes AJOUTÉES (v1.1) : additives et nullables, les anciennes lignes restent lisibles (NULL =
# « non enregistrée »). Aucune colonne n'est supprimée ni modifiée.
ADDED_COLUMNS = {
    "payments": [("model_proba", "REAL"),      # probabilité brute du modèle
                 ("rule_floor", "TEXT"),       # JSON : garde-fous ayant imposé le plancher + seuils appliqués
                 ("features_json", "TEXT")],   # features au moment du scoring (JSON)
}
ADDED_INDEXES = ["CREATE INDEX IF NOT EXISTS ix_payments_created ON payments(created_at)"]
_MIGRATED: set[str] = set()


def migrate(conn: sqlite3.Connection) -> None:
    """Ajouts rétro-compatibles uniquement (ALTER TABLE ... ADD COLUMN, CREATE INDEX IF NOT EXISTS)."""
    for table, cols in ADDED_COLUMNS.items():
        have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        if not have:
            continue        # table pas encore créée (base vide) : init_schema s'en chargera
        for name, typ in cols:
            if name not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {typ}")
    if {r[1] for r in conn.execute("PRAGMA table_info(payments)")}:
        for ddl in ADDED_INDEXES:
            conn.execute(ddl)


@contextmanager
def immediate(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """BEGIN IMMEDIATE ... COMMIT ; ROLLBACK complet sur toute exception."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")
