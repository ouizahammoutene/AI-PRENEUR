"""normal_behavior.py - Transactions legitimes (comportement normal).

Chaque payeur suit son profil latent : montant typique, heures preferees, commercants
habituels (Zipf), 1 a 2 appareils, wilaya d'attache. Rythmes jour/semaine (week-end
vendredi-samedi). Bruit realiste integre : voyages, nouveaux commercants, 2e appareil,
heures decalees, gros achats (queue lourde). Aucune fraude ici (etape 2).
DONNEES SYNTHETIQUES.
"""
from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from sim import config as C
from sim.entities import CATEGORY_NAMES, TZ_OFFSET, World

INPUT_COLUMNS = [
    "tx_id", "timestamp", "payer_id", "merchant_id", "amount_dzd", "qr_type",
    "qr_age_seconds", "beneficiary_account_id", "payer_device_id", "device_os",
    "payer_lat", "payer_lon", "payer_wilaya", "data_origin",
]

_MED = np.array([C.CATEGORIES[c]["median_dzd"] for c in CATEGORY_NAMES], dtype=float)
_SIG = np.array([C.CATEGORIES[c]["sigma"] for c in CATEGORY_NAMES])
_STEP = np.array([C.CATEGORIES[c]["step"] for c in CATEGORY_NAMES], dtype=float)
_HOUR_CDF = np.cumsum([C.hour_weights(c) for c in CATEGORY_NAMES], axis=1)


def day_probabilities(cfg: C.SimConfig) -> np.ndarray:
    """Probabilite de chaque jour (rythme hebdomadaire, week-end vendredi-samedi)."""
    w = np.array([C.WEEKDAY_MULTIPLIER[(cfg.start_date + timedelta(days=d)).weekday()]
                  for d in range(cfg.n_days)])
    return w / w.sum()


def draw_amounts(rng, cat_idx: np.ndarray, amount_mult: float) -> np.ndarray:
    """Meme formule que config.amount_summary : arrondi, plancher, plafond."""
    n = len(cat_idx)
    k = np.where(rng.random(n) < C.TAIL_PROB, C.TAIL_SIGMA_MULT, 1.0)
    raw = _MED[cat_idx] * amount_mult * np.exp(_SIG[cat_idx] * rng.normal(size=n) * k)
    amt = np.round(raw / _STEP[cat_idx]) * _STEP[cat_idx]
    return np.clip(amt, C.MIN_AMOUNT_DZD, C.MAX_AMOUNT_DZD).astype(np.int64)


def generate_normal_transactions(world: World, cfg: C.SimConfig, rng: np.random.Generator) -> pd.DataFrame:
    day_p = day_probabilities(cfg)
    lam_base = cfg.mean_tx_per_payer_day * cfg.n_days
    cols = {k: [] for k in ("payer", "merch", "secs", "amount", "age", "static", "dev", "lat", "lon", "devpayer")}

    for i, prof in enumerate(world.profiles):
        n = int(rng.poisson(lam_base * prof.activity))
        if n == 0:
            continue
        # ---- commercant : habituel / local / voyage ----
        local_idx, local_w = world.pools[prof.home_wilaya]
        remote_idx, remote_w = world.remote_pools[prof.home_wilaya]
        is_local = rng.random(n) < C.P_LOCAL_MERCHANT
        is_hab = rng.random(n) < C.P_HABITUAL_MERCHANT
        m = np.empty(n, dtype=np.int64)
        s1, s2, s3 = is_local & is_hab, is_local & ~is_hab, ~is_local
        m[s1] = rng.choice(prof.habitual_idx, size=int(s1.sum()), p=prof.habitual_w)
        m[s2] = rng.choice(local_idx, size=int(s2.sum()), p=local_w)
        m[s3] = rng.choice(remote_idx, size=int(s3.sum()), p=remote_w)
        cat = world.merchant_cat_idx[m]

        # ---- montant, jour, heure ----
        amount = draw_amounts(rng, cat, prof.amount_mult)
        day = rng.choice(cfg.n_days, size=n, p=day_p)
        hbin = np.minimum((rng.random(n)[:, None] > _HOUR_CDF[cat]).sum(axis=1), 23)
        hour_f = (hbin + rng.random(n) + prof.hour_shift) % 24
        secs = day * 86400 + np.minimum((hour_f * 3600).astype(np.int64), 86399)

        # ---- QR, appareil, position ----
        static = rng.random(n) < world.merchant_static_prob[m]
        age = np.clip(np.round(np.exp(rng.normal(np.log(C.DYNAMIC_QR_AGE_MEDIAN_S),
                                                 C.DYNAMIC_QR_AGE_SIGMA, n))),
                      *C.DYNAMIC_QR_AGE_CLIP_S).astype(np.int64)
        dev = rng.choice(len(prof.device_ids), size=n, p=prof.device_probs)
        lat = world.merchant_lat[m] + rng.normal(0, C.GPS_NOISE_KM / 111.0, n)
        lon = world.merchant_lon[m] + rng.normal(
            0, C.GPS_NOISE_KM / (111.0 * np.cos(np.radians(world.merchant_lat[m]))), n)

        for key, val in (("payer", np.full(n, i)), ("merch", m), ("secs", secs), ("amount", amount),
                         ("age", age), ("static", static), ("dev", dev), ("lat", lat), ("lon", lon)):
            cols[key].append(val)
        cols["devpayer"].append(
            (np.array(prof.device_ids, dtype=object)[dev], np.array(prof.device_os, dtype=object)[dev]))

    payer = np.concatenate(cols["payer"])
    merch = np.concatenate(cols["merch"])
    secs = np.concatenate(cols["secs"])
    static = np.concatenate(cols["static"])
    age = np.concatenate(cols["age"])
    dev_id = np.concatenate([d[0] for d in cols["devpayer"]])
    dev_os = np.concatenate([d[1] for d in cols["devpayer"]])

    order = np.argsort(secs, kind="stable")  # tri chronologique, deterministe
    payer, merch, secs, static, age = payer[order], merch[order], secs[order], static[order], age[order]
    dev_id, dev_os = dev_id[order], dev_os[order]
    amount = np.concatenate(cols["amount"])[order]
    lat = np.concatenate(cols["lat"])[order]
    lon = np.concatenate(cols["lon"])[order]

    base = np.datetime64(f"{cfg.start_date.isoformat()}T00:00:00")
    ts = np.char.add(np.datetime_as_string(base + secs.astype("timedelta64[s]"), unit="s"), TZ_OFFSET)
    mer = world.merchants
    n_tx = len(secs)

    qr_age = pd.Series(age, dtype="Int64")
    qr_age[static] = pd.NA  # age du QR seulement pour les QR dynamiques

    return pd.DataFrame({
        "tx_id": [f"T{i + 1:07d}" for i in range(n_tx)],
        "timestamp": ts,
        "payer_id": world.users["payer_id"].to_numpy()[payer],
        "merchant_id": mer["merchant_id"].to_numpy()[merch],
        "amount_dzd": amount.astype(np.int64),
        "qr_type": np.where(static, "static", "dynamic"),
        "qr_age_seconds": qr_age,
        "beneficiary_account_id": mer["registered_account_id"].to_numpy()[merch],
        "payer_device_id": dev_id,
        "device_os": dev_os,
        "payer_lat": np.round(lat, 5),
        "payer_lon": np.round(lon, 5),
        "payer_wilaya": world.merchant_wilaya[merch],
        "data_origin": C.DATA_ORIGIN,
    })[INPUT_COLUMNS]
