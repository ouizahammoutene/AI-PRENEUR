"""Les features d'une transaction ne dépendent que du PASSÉ : ajouter des transactions
futures ne change rien (hors ligne comme en ligne)."""
from datetime import timedelta

import pandas as pd

from app import config, db
from app.services import engine_runtime
from engine.feature_pipeline import build_feature_table


def test_offline_features_invariant_to_future_rows(raw_tables, offline_features):
    tx, m, u = raw_tables
    F_full, _ = offline_features
    cutoff = tx["timestamp"].iloc[20000]
    past = tx[tx["timestamp"] < cutoff]
    F_past = build_feature_table(past, m, u)
    pd.testing.assert_frame_equal(F_past.reset_index(drop=True),
                                  F_full.iloc[: len(F_past)].reset_index(drop=True))


def test_positive_control_past_change_does_change_features(raw_tables):
    """Contrôle positif (le test d'invariance n'est pas vide) : modifier un paiement PASSÉ
    d'un payeur change les features de son paiement suivant."""
    tx, m, u = raw_tables
    sub = tx.head(4000).reset_index(drop=True)
    counts = sub.groupby("payer_id").cumcount()
    j = int(counts[counts >= 4].index[-1])          # paiement avec >= 4 paiements antérieurs du payeur
    payer = sub.loc[j, "payer_id"]
    i = int(sub.index[sub["payer_id"] == payer][0])  # premier paiement de ce payeur
    base = build_feature_table(sub, m, u)
    sub.loc[i, "amount_dzd"] = 250_000
    changed = build_feature_table(sub, m, u)
    assert base.loc[j, "amount_z"] != changed.loc[j, "amount_z"]


def test_online_state_ignores_future_payments(conn, demo):
    payer, merchant = demo["Client habituel"], demo["Commerçant habituel"]
    now = config.now()
    s1 = engine_runtime.build_state(conn, payer, merchant, config.fmt(now), "D-XYZ")
    with db.immediate(conn):
        conn.execute(
            "INSERT INTO payments (id, payer_user_id, merchant_id, amount_centimes, device_id, payer_lat, payer_lon, "
            "created_at, status, source) VALUES ('FUTUR1', ?, ?, 999900, 'D-XYZ', 30.0, 1.0, ?, 'SETTLED', 'live')",
            (payer, merchant, config.fmt(now + timedelta(minutes=5))))
    s2 = engine_runtime.build_state(conn, payer, merchant, config.fmt(now), "D-XYZ")
    assert s1 == s2
