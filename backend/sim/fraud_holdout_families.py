"""fraud_holdout_families.py - Familles RESERVEES AU TEST (jours 51-60) et au Lab.

Jamais vues a l'entrainement ni pour choisir les seuils : elles mesurent la generalisation.
  beneficiary_mismatch_dynamic  QR dynamique altere (appli piegee) : beneficiaire != commercant,
                                payeur, appareil, commercant et montant habituels
  impossible_travel             paiement a plus de 250 km du paiement precedent, quelques
                                minutes apres (identifiants clones / appareil inconnu une fois sur deux)
DONNEES SYNTHETIQUES.
"""
from __future__ import annotations

import numpy as np

from sim import config as C
from sim.fraud_common import Ctx, haversine_km

N_ATTACKS = {"beneficiary_mismatch_dynamic": 25, "impossible_travel": 60}
HOLDOUT_FAMILIES = tuple(N_ATTACKS)
DEFAULTS = {
    "beneficiary_mismatch_dynamic": {"n_tx": (2, 5)},
    "impossible_travel": {"new_device_prob": 0.5, "min_km": 250.0, "delay_min": (5, 40), "mult": (2, 10)},
}


def beneficiary_mismatch_dynamic(ctx: Ctx, n: int, days=None) -> None:
    lo, hi = days or C.SPLIT_DAYS["test"]
    P = ctx.p("beneficiary_mismatch_dynamic", DEFAULTS["beneficiary_mismatch_dynamic"])
    for k in range(n):
        p = ctx.rng.choice(ctx.active_payers)
        dev, os_ = ctx.main_device.loc[p]
        m = ctx.fav_merchant[p]
        mm = ctx.mer.loc[m]
        acc = ctx.mule_account()
        day = ctx.pick_day(lo, hi)
        t = ctx.day_secs(day, 8, 14)
        med = float(ctx.payer_median[p])
        for _ in range(int(ctx.rng.integers(*P["n_tx"]))):
            if t >= day * 86400:  # l'attaque reste dans sa journee (jamais a cheval sur deux splits)
                break
            lat, lon = ctx.gps(mm["lat"], mm["lon"])
            ctx.row(secs=t, payer=p, merchant=m, amount=ctx.round_amount(med * ctx.rng.uniform(0.6, 1.6)),
                    qr_type="dynamic", device=dev, os_=os_, lat=lat, lon=lon, beneficiary=acc,
                    is_fraud=1, family="beneficiary_mismatch_dynamic", attack=f"BMD{k:03d}")
            t += int(ctx.rng.uniform(1800, 4 * 3600))


def impossible_travel(ctx: Ctx, n: int, days=None) -> None:
    lo, hi = days or C.SPLIT_DAYS["test"]
    P = ctx.p("impossible_travel", DEFAULTS["impossible_travel"])
    tx = ctx.tx
    window = tx[(tx["secs"] >= (lo - 1) * 86400 + 6 * 3600) & (tx["secs"] < hi * 86400 - 3 * 3600)
                & (tx["is_fraud"] == 0) & tx["payer_id"].isin(ctx.active_payers)]
    anchors = window.sample(n=n, random_state=int(ctx.rng.integers(1 << 31)))
    for k, (_, a) in enumerate(anchors.iterrows()):
        p = a["payer_id"]
        far = [m for m in ctx.merchants["merchant_id"].to_numpy()
               if haversine_km(a["payer_lat"], a["payer_lon"], ctx.mer.loc[m, "lat"], ctx.mer.loc[m, "lon"]) > P["min_km"]]
        if not far:
            continue
        if ctx.rng.random() < P["new_device_prob"]:
            dev, os_ = ctx.new_device()
        else:
            dev, os_ = ctx.main_device.loc[p]
        t = int(a["secs"]) + int(ctx.rng.uniform(*P["delay_min"]) * 60)
        med = float(ctx.payer_median[p])
        for _ in range(1 if ctx.rng.random() < 0.6 else 2):
            m = ctx.rng.choice(far)
            mm = ctx.mer.loc[m]
            lat, lon = ctx.gps(mm["lat"], mm["lon"])
            ctx.row(secs=t, payer=p, merchant=m, amount=ctx.round_amount(med * ctx.rng.uniform(*P["mult"])),
                    qr_type="dynamic", device=dev, os_=os_, lat=lat, lon=lon,
                    is_fraud=1, family="impossible_travel", attack=f"IMT{k:03d}")
            t += int(ctx.rng.uniform(120, 900))


def inject(ctx: Ctx, counts: dict | None = None, days=None) -> None:
    c = dict(N_ATTACKS, **(counts or {}))
    if c.get("beneficiary_mismatch_dynamic", 0) > 0:
        beneficiary_mismatch_dynamic(ctx, c["beneficiary_mismatch_dynamic"], days)
    if c.get("impossible_travel", 0) > 0:
        impossible_travel(ctx, c["impossible_travel"], days)
