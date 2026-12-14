"""Features d'une transaction = f(transaction, état passé). Fonction PURE, partagée par
l'entraînement, l'évaluation, le Lab et la production. Aucun label en entrée."""
from __future__ import annotations

import math

from .contract import QRType, Transaction
from .feature_state import amount_log

FEATURE_NAMES = [
    "amount_log", "amount_z", "amount_ratio",
    "payer_n_hist_log", "payer_n_10m", "payer_n_1h", "payer_n_24h", "payer_sum_1h_log",
    "device_missing", "device_known", "device_n_prev_log", "device_age_h", "device_n_1h", "n_devices_24h",
    "payer_merchant_n_log",
    "dist_last_km", "speed_kmh", "minutes_since_last", "dist_payer_merchant_km",
    "hour", "is_night",
    "merchant_age_days", "merchant_n_hist_log", "merchant_n_1h", "merchant_n_24h",
    "merchant_payers_24h", "merchant_fanin_ratio",
    "qr_static", "qr_age_s", "beneficiary_mismatch", "payer_account_age_days",
]

MIN_HISTORY = 3
MIN_LOG_STD = 0.30
NO_DEVICE_AGE_H = 0.0
CAP_AGE_H = 24 * 30.0


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(min(1.0, a)))


def _hours(a, b) -> float:
    return (a - b).total_seconds() / 3600.0


def compute_features(tx: Transaction, state: dict) -> dict[str, float]:
    ts = tx.timestamp
    la = amount_log(tx.amount_centimes)
    p = state["payer"]
    n = p["n"]
    if n >= MIN_HISTORY:
        mean = p["log_sum"] / n
        std = max(MIN_LOG_STD, math.sqrt(max(0.0, p["log_sq"] / n - mean * mean)))
        z, ratio = (la - mean) / std, math.expm1(la) / max(1.0, math.expm1(mean))
    else:
        z, ratio = 0.0, 1.0

    recent = state["payer_recent"]
    n10 = sum(1 for r in recent if _hours(ts, r[0]) <= 1 / 6)
    in_1h = [r for r in recent if _hours(ts, r[0]) <= 1.0]
    dev = state["device"]
    device_missing = tx.device_id is None
    device_known = 1.0 if dev["n"] > 0 else 0.0
    device_age = NO_DEVICE_AGE_H if dev["first_seen"] is None else min(CAP_AGE_H, _hours(ts, dev["first_seen"]))
    device_n_1h = sum(1 for r in in_1h if tx.device_id is not None and r[2] == tx.device_id)
    devs_24h = {r[2] for r in recent if r[2]} | ({tx.device_id} if tx.device_id else set())

    last = state["last"]
    dist_last = speed = 0.0
    minutes_last = 24 * 60.0
    if last is not None:
        minutes_last = min(24 * 60.0, max(0.0, _hours(ts, last["ts"]) * 60))
        if tx.payer_lat is not None and tx.payer_lon is not None:
            dist_last = haversine_km(last["lat"], last["lon"], tx.payer_lat, tx.payer_lon)
            speed = min(5000.0, dist_last / max(minutes_last / 60.0, 1 / 60))
    dist_pm = 0.0
    if None not in (tx.payer_lat, tx.payer_lon, tx.merchant_lat, tx.merchant_lon):
        dist_pm = haversine_km(tx.payer_lat, tx.payer_lon, tx.merchant_lat, tx.merchant_lon)

    m = state["merchant"]
    m_created = m["created_at"]
    m_age = 3650.0 if m_created is None else min(3650.0, max(0.0, _hours(ts, m_created) / 24))
    mrec = state["merchant_recent"]
    m_n1h = sum(1 for r in mrec if _hours(ts, r[0]) <= 1.0)
    m_payers = len({r[1] for r in mrec})
    if m["n"] > 0 and m["first_ts"] is not None:
        days_active = max(1.0, _hours(ts, m["first_ts"]) / 24)
        daily = m["n"] / days_active
    else:
        daily = 0.0
    fanin = m_payers / (daily + 1.0)

    acc = p["account_created_at"]
    static = tx.qr_type == QRType.STATIC
    mismatch = (tx.qr_beneficiary_id is not None and tx.merchant_account_id is not None
                and tx.qr_beneficiary_id != tx.merchant_account_id)
    return {
        "amount_log": la, "amount_z": z, "amount_ratio": ratio,
        "payer_n_hist_log": math.log1p(n), "payer_n_10m": float(n10), "payer_n_1h": float(len(in_1h)),
        "payer_n_24h": float(len(recent)), "payer_sum_1h_log": math.log1p(sum(r[1] for r in in_1h) / 100),
        "device_missing": float(device_missing), "device_known": device_known,
        "device_n_prev_log": math.log1p(dev["n"]), "device_age_h": device_age, "device_n_1h": float(device_n_1h),
        "n_devices_24h": float(len(devs_24h)),
        "payer_merchant_n_log": math.log1p(state["payer_merchant_n"]),
        "dist_last_km": dist_last, "speed_kmh": speed, "minutes_since_last": minutes_last,
        "dist_payer_merchant_km": dist_pm,
        "hour": ts.hour + ts.minute / 60, "is_night": float(ts.hour < 6),
        "merchant_age_days": m_age, "merchant_n_hist_log": math.log1p(m["n"]),
        "merchant_n_1h": float(m_n1h), "merchant_n_24h": float(len(mrec)),
        "merchant_payers_24h": float(m_payers), "merchant_fanin_ratio": fanin,
        "qr_static": float(static), "qr_age_s": -1.0 if static or tx.qr_age_s is None else float(tx.qr_age_s),
        "beneficiary_mismatch": float(mismatch),
        "payer_account_age_days": -1.0 if acc is None else max(0.0, _hours(ts, acc) / 24),
    }


def vector(feats: dict) -> list[float]:
    return [feats[k] for k in FEATURE_NAMES]
