"""Correspondance CSV -> contrat moteur (docs/CONTRAT.md §2). Seul endroit qui connaît les
noms de colonnes des CSV. Les labels (labels.csv) ne passent JAMAIS par ici."""
from __future__ import annotations

from datetime import datetime

import pandas as pd

from .contract import QRType, Transaction

CSV_TO_CONTRACT = {
    "tx_id": "transaction_id", "qr_age_seconds": "qr_age_s",
    "beneficiary_account_id": "qr_beneficiary_id", "payer_device_id": "device_id",
}


def _opt(v):
    return None if v is None or (isinstance(v, float) and v != v) or v is pd.NA or v == "" else v


def row_to_transaction(r: dict, merchant: dict) -> Transaction:
    age = _opt(r.get("qr_age_seconds"))
    return Transaction(
        transaction_id=r["tx_id"], timestamp=datetime.fromisoformat(r["timestamp"]),
        payer_id=r["payer_id"], merchant_id=r["merchant_id"],
        amount_centimes=int(r["amount_dzd"]) * 100, qr_type=QRType(r["qr_type"]),
        qr_age_s=None if age is None else float(age),
        device_id=_opt(r.get("payer_device_id")), device_os=_opt(r.get("device_os")),
        payer_lat=_opt(r.get("payer_lat")), payer_lon=_opt(r.get("payer_lon")),
        merchant_lat=merchant["lat"], merchant_lon=merchant["lon"], merchant_category=merchant["category"],
        qr_beneficiary_id=_opt(r.get("beneficiary_account_id")),
        merchant_account_id=merchant["registered_account_id"],
    )
