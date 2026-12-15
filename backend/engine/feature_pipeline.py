"""Table de features HORS LIGNE : parcours chronologique du dataset, état passé en mémoire
(OfflineStateBuilder), MÊME compute_features que la production. Utilisé par l'entraînement,
l'évaluation et le Lab. N'ouvre jamais labels.csv."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd

from .feature_state import OfflineStateBuilder
from .features import FEATURE_NAMES, compute_features
from .io_mapping import row_to_transaction

FORBIDDEN_INPUT_COLUMNS = {"is_fraud", "fraud_family", "attack_id", "hard_legit_type", "split", "label_source"}


def load_raw(raw_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    tx = pd.read_csv(raw_dir / "transactions.csv", dtype={"qr_age_seconds": "Int64"}, keep_default_na=True)
    merchants = pd.read_csv(raw_dir / "merchants.csv")
    users = pd.read_csv(raw_dir / "users.csv")
    return tx, merchants, users


def build_feature_table(tx: pd.DataFrame, merchants: pd.DataFrame, users: pd.DataFrame,
                        keep_transactions: bool = False) -> pd.DataFrame | tuple:
    leak = FORBIDDEN_INPUT_COLUMNS & set(tx.columns)
    if leak:
        raise ValueError(f"colonnes de label interdites en entrée : {sorted(leak)}")
    mer = merchants.set_index("merchant_id").to_dict("index")
    builder = OfflineStateBuilder(
        payer_created={p: datetime.fromisoformat(t) for p, t in zip(users["payer_id"], users["account_created_at"])},
        merchant_created={m: datetime.fromisoformat(t) for m, t in zip(merchants["merchant_id"], merchants["created_at"])},
    )
    tx = tx.sort_values("timestamp", kind="stable")
    rows, txs, current = [], [], None
    for r in tx.to_dict("records"):
        t = row_to_transaction(r, mer[r["merchant_id"]])
        if current is not None and t.timestamp != current:
            builder.commit()
        current = t.timestamp
        f = compute_features(t, builder.state_for(t.timestamp, t.payer_id, t.merchant_id, t.device_id))
        f["tx_id"] = r["tx_id"]
        rows.append(f)
        if keep_transactions:
            txs.append(t)
        builder.add(t.timestamp, t.payer_id, t.merchant_id, t.amount_centimes, t.device_id, t.payer_lat, t.payer_lon)
    out = pd.DataFrame(rows)[["tx_id"] + FEATURE_NAMES]
    return (out, txs) if keep_transactions else out
