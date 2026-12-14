"""Même pipeline en ligne et hors ligne : l'état lu en base (production) et l'état reconstruit
en mémoire (entraînement / Lab) donnent les MÊMES features."""
import math
from datetime import datetime, timedelta

import numpy as np
import pytest

from app import config
from app.services import engine_runtime
from engine.features import FEATURE_NAMES, compute_features


def test_online_db_features_equal_offline(conn, offline_features, seeded_template):
    F, txs = offline_features
    shift = conn.execute("SELECT details_json FROM audit_log WHERE action='DATABASE_SEEDED'").fetchone()[0]
    import json
    shift_days = json.loads(shift)["shift_days"]
    rng = np.random.default_rng(0)
    idx = rng.choice(len(txs), size=400, replace=False)
    recs = F.to_dict("records")
    for i in idx:
        t = txs[i]
        t2 = t.model_copy(update={"timestamp": t.timestamp + timedelta(days=shift_days)})
        now_s = config.fmt(t2.timestamp)
        state = engine_runtime.build_state(conn, t2.payer_id, t2.merchant_id, now_s, t2.device_id)
        online = compute_features(t2, state)
        for k in FEATURE_NAMES:
            assert math.isclose(online[k], recs[i][k], rel_tol=1e-9, abs_tol=1e-9), (t.transaction_id, k, online[k], recs[i][k])
