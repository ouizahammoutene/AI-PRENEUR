"""entities.py - Monde simule : payeurs, commercants, appareils, comptes.

Les profils latents (habitudes, appareils, commercants habituels...) vivent UNIQUEMENT en
memoire (PayerProfile). Ils ne sont jamais ecrits dans les CSV. DONNEES SYNTHETIQUES.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from sim import config as C

TZ_OFFSET = "+01:00"  # heure d'Alger (UTC+1, pas d'heure d'ete)
CATEGORY_NAMES = list(C.CATEGORIES)
WILAYA_NAMES = list(C.WILAYAS)
_TX_SHARE = np.array([C.CATEGORIES[c]["tx_share"] for c in CATEGORY_NAMES])
_STATIC_CONC = 3.0  # concentration de la loi Beta de la part de QR statique d'un commercant


@dataclass
class PayerProfile:
    """Profil LATENT d'un payeur (jamais exporte)."""
    activity: float            # multiplicateur du rythme de transactions (moyenne 1)
    amount_mult: float         # habitude de montant propre au payeur (log-normale)
    hour_shift: float          # decalage horaire personnel (heures)
    home_wilaya: str
    device_ids: list
    device_os: list
    device_probs: np.ndarray
    habitual_idx: np.ndarray   # indices de commercants habituels
    habitual_w: np.ndarray     # poids Zipf (queue lourde)


@dataclass
class World:
    cfg: C.SimConfig
    users: pd.DataFrame
    merchants: pd.DataFrame
    profiles: list
    merchant_cat_idx: np.ndarray
    merchant_wilaya: np.ndarray
    merchant_lat: np.ndarray
    merchant_lon: np.ndarray
    merchant_static_prob: np.ndarray   # latent
    pools: dict                        # wilaya -> (indices locaux, poids)
    remote_pools: dict                 # wilaya -> (indices hors wilaya, poids)


def _iso_before_start(rng, n, low_days, high_days, start_date) -> np.ndarray:
    """n horodatages ISO 8601 (heure d'Alger) entre low_days et high_days avant le jour 1."""
    base = np.datetime64(f"{start_date.isoformat()}T00:00:00")
    secs = rng.integers(low_days * 86400, high_days * 86400, size=n)
    dt = base - secs.astype("timedelta64[s]")
    return np.char.add(np.datetime_as_string(dt, unit="s"), TZ_OFFSET)


def _pool_weights(idx: np.ndarray, merchant_cat_idx: np.ndarray) -> np.ndarray:
    """Poids de choix d'un commercant dans un pool : respecte les parts de transactions par categorie."""
    cats = merchant_cat_idx[idx]
    counts = np.bincount(cats, minlength=len(CATEGORY_NAMES))
    w = _TX_SHARE[cats] / counts[cats]
    return w / w.sum()


def build_world(cfg: C.SimConfig, rng: np.random.Generator) -> World:
    n_m, n_p = cfg.n_merchants, cfg.n_payers
    w_names = np.array(WILAYA_NAMES)
    w_probs = np.array([C.WILAYAS[w]["weight"] for w in WILAYA_NAMES])

    # ---------------- commercants ----------------
    cat_probs = np.array([C.CATEGORIES[c]["merchant_share"] for c in CATEGORY_NAMES])
    m_cat = rng.choice(len(CATEGORY_NAMES), size=n_m, p=cat_probs)
    m_wil = w_names[rng.choice(len(WILAYA_NAMES), size=n_m, p=w_probs)]
    c_lat = np.array([C.WILAYAS[w]["lat"] for w in m_wil])
    c_lon = np.array([C.WILAYAS[w]["lon"] for w in m_wil])
    m_lat = c_lat + rng.normal(0, C.MERCHANT_SPREAD_KM / 111.0, n_m)
    m_lon = c_lon + rng.normal(0, C.MERCHANT_SPREAD_KM / (111.0 * np.cos(np.radians(c_lat))), n_m)
    s = C.STATIC_QR_SHARE
    static_prob = rng.beta(_STATIC_CONC * s, _STATIC_CONC * (1 - s), size=n_m)

    merchants = pd.DataFrame({
        "merchant_id": [f"M{i + 1:05d}" for i in range(n_m)],
        "category": [CATEGORY_NAMES[i] for i in m_cat],
        "wilaya": m_wil,
        "lat": np.round(m_lat, 5),
        "lon": np.round(m_lon, 5),
        "created_at": _iso_before_start(rng, n_m, 60, C.ACCOUNT_AGE_DAYS[1], cfg.start_date),
        "registered_account_id": [f"ACC_M{i + 1:05d}" for i in range(n_m)],
    })

    # ---------------- pools de commercants par wilaya ----------------
    all_idx = np.arange(n_m)
    pools, remote_pools = {}, {}
    for w in WILAYA_NAMES:
        local = np.where(m_wil == w)[0]
        remote = np.where(m_wil != w)[0]
        local = local if len(local) else all_idx
        remote = remote if len(remote) else all_idx
        pools[w] = (local, _pool_weights(local, m_cat))
        remote_pools[w] = (remote, _pool_weights(remote, m_cat))

    # ---------------- payeurs ----------------
    home = w_names[rng.choice(len(WILAYA_NAMES), size=n_p, p=w_probs)]
    users = pd.DataFrame({
        "payer_id": [f"P{i + 1:05d}" for i in range(n_p)],
        "home_wilaya": home,
        "account_created_at": _iso_before_start(rng, n_p, *C.ACCOUNT_AGE_DAYS, cfg.start_date),
    })

    os_names = list(C.DEVICE_OS_PROBS)
    os_probs = np.array([C.DEVICE_OS_PROBS[o] for o in os_names])
    nd_vals = list(C.N_DEVICES_PROBS)
    nd_probs = np.array([C.N_DEVICES_PROBS[k] for k in nd_vals])
    sig = C.PAYER_ACTIVITY_SIGMA

    profiles, dev_counter = [], 0
    for i in range(n_p):
        nd = int(rng.choice(nd_vals, p=nd_probs))
        dev_ids = [f"D{dev_counter + k + 1:06d}" for k in range(nd)]
        dev_counter += nd
        dev_os = [os_names[j] for j in rng.choice(len(os_names), size=nd, p=os_probs)]
        dev_p = np.array([1.0]) if nd == 1 else np.array([0.85, 0.15])

        local_idx, local_w = pools[home[i]]
        n_hab = min(int(rng.integers(C.N_HABITUAL_MERCHANTS[0], C.N_HABITUAL_MERCHANTS[1] + 1)), len(local_idx))
        chosen = rng.permutation(rng.choice(local_idx, size=n_hab, replace=False, p=local_w))
        zipf = np.arange(1, n_hab + 1, dtype=float) ** (-C.HABITUAL_ZIPF_S)

        profiles.append(PayerProfile(
            activity=float(np.exp(rng.normal(-sig * sig / 2, sig))),
            amount_mult=float(np.exp(rng.normal(0.0, C.PAYER_AMOUNT_SIGMA))),
            hour_shift=float(rng.normal(0.0, 1.2)),
            home_wilaya=str(home[i]),
            device_ids=dev_ids, device_os=dev_os, device_probs=dev_p,
            habitual_idx=chosen, habitual_w=zipf / zipf.sum(),
        ))

    return World(cfg=cfg, users=users, merchants=merchants, profiles=profiles,
                 merchant_cat_idx=m_cat, merchant_wilaya=m_wil, merchant_lat=m_lat,
                 merchant_lon=m_lon, merchant_static_prob=static_prob,
                 pools=pools, remote_pools=remote_pools)
