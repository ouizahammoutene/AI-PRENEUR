"""Configuration et horloge de l'application (Phase 1).

Tous les horodatages en base sont au format fixe `YYYY-MM-DDTHH:MM:SS.mmm+01:00`
(heure d'Alger, pas d'heure d'ete) : la comparaison de chaines = comparaison de dates.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent
RAW_DIR = PROJECT_DIR / "data" / "raw"

DB_PATH = Path(os.environ.get("QRS_DB_PATH", BACKEND_DIR / "qr_sentinel.db"))

TZ_ALGIERS = timezone(timedelta(hours=1))
PAYMENT_REQUEST_TTL_S = int(os.environ.get("QRS_PAYMENT_REQUEST_TTL_S", "300"))
SESSION_TTL_S = 12 * 3600
PUBLIC_BASE_URL = os.environ.get("QRS_PUBLIC_BASE_URL", "http://localhost:5173")
# Simulations de démo (ex. QR dynamique altéré) : activées par défaut, désactivables avec QRS_DEMO_SIMULATIONS=0.
DEMO_SIMULATIONS = os.environ.get("QRS_DEMO_SIMULATIONS", "1").strip().lower() not in ("0", "false", "non", "no", "off")

# Soldes de demo (centimes). DONNEES SYNTHETIQUES.
DEMO_PAYER_BALANCE_CENTIMES = 50_000 * 100       # 50 000 DZD
DEMO_LOW_BALANCE_CENTIMES = 500 * 100            # 500 DZD (cas "solde insuffisant")
MAX_REQUEST_AMOUNT_CENTIMES = 1_000_000 * 100    # garde-fou : 1 000 000 DZD

ANALYST_ID = "A0001"


def now() -> datetime:
    return datetime.now(TZ_ALGIERS)


def fmt(dt: datetime) -> str:
    """Format unique de stockage (millisecondes, +01:00)."""
    dt = dt.astimezone(TZ_ALGIERS)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}+01:00"


def parse(s: str) -> datetime:
    return datetime.fromisoformat(s)
