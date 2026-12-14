"""hard_legit.py - Paiements LEGITIMES qui ressemblent a des fraudes (is_fraud = 0).

  new_phone            le payeur change de telephone : ses paiements suivants viennent
                       d'un appareil inconnu (les 3 premiers sont etiquetes)
  small_burst_known    3 a 5 petits paiements en 30 min, appareil habituel (courses, recharges)
  big_purchase         achat de 8 a 20 fois la mediane, en journee, appareil habituel
  traveler             voyage dans une autre wilaya, avec un delai de route plausible (>= 6 h)
  new_popular_merchant nouveau commerce legitime : beaucoup de clients locaux des l'ouverture
Ils servent a mesurer les fausses alertes. DONNEES SYNTHETIQUES.
"""
from __future__ import annotations

import numpy as np

from sim import config as C
from sim.fraud_common import DAY_S, Ctx

N_CASES = {"new_phone": 120, "small_burst_known": 150, "big_purchase": 200, "traveler": 100,
           "new_popular_merchant": 6}


def new_phone(ctx: Ctx, n: int) -> None:
    tx = ctx.tx
    for p in ctx.rng.choice(ctx.active_payers, size=n, replace=False):
        rows = tx.index[(tx["payer_id"] == p) & (tx["is_fraud"] == 0)]
        if len(rows) < 10:
            continue
        cut = int(ctx.rng.integers(len(rows) // 3, len(rows) - 4))
        after = rows[cut:]
        dev, os_ = ctx.new_device()
        tx.loc[after, ["payer_device_id", "device_os"]] = [dev, os_]
        tx.loc[after[:3], "hard_legit_type"] = "new_phone"


def small_burst_known(ctx: Ctx, n: int) -> None:
    for _ in range(n):
        p = ctx.rng.choice(ctx.active_payers)
        dev, os_ = ctx.main_device.loc[p]
        local = ctx.merchants[(ctx.merchants["wilaya"] == ctx.home[p]) &
                              ctx.merchants["category"].isin(["boulangerie", "recharge_telephonique",
                                                              "alimentation", "transport_taxi"])]["merchant_id"].to_numpy()
        if len(local) == 0:
            continue
        t = ctx.day_secs(ctx.pick_day(1, C.N_DAYS), 7, 21)
        ms = ctx.rng.choice(local, size=2)
        for _ in range(int(ctx.rng.integers(3, 6))):
            m = ctx.rng.choice(ms)
            mm = ctx.mer.loc[m]
            lat, lon = ctx.gps(mm["lat"], mm["lon"])
            ctx.row(secs=t, payer=p, merchant=m, amount=ctx.round_amount(ctx.rng.uniform(100, 900)),
                    qr_type="static", device=dev, os_=os_, lat=lat, lon=lon, hard="small_burst_known")
            t += int(ctx.rng.uniform(60, 600))


def big_purchase(ctx: Ctx, n: int) -> None:
    cands = ctx.merchants.loc[ctx.merchants["category"].isin(["vetements", "services", "alimentation"])]
    for _ in range(n):
        p = ctx.rng.choice(ctx.active_payers)
        dev, os_ = ctx.main_device.loc[p]
        local = cands[cands["wilaya"] == ctx.home[p]]["merchant_id"].to_numpy()
        if len(local) == 0:
            continue
        m = ctx.rng.choice(local)
        mm = ctx.mer.loc[m]
        lat, lon = ctx.gps(mm["lat"], mm["lon"])
        amt = ctx.round_amount(max(5000.0, float(ctx.payer_median[p]) * ctx.rng.uniform(8, 20)), 500)
        ctx.row(secs=ctx.day_secs(ctx.pick_day(1, C.N_DAYS), 10, 19), payer=p, merchant=m, amount=amt,
                qr_type="dynamic", device=dev, os_=os_, lat=lat, lon=lon, hard="big_purchase")


def traveler(ctx: Ctx, n: int) -> None:
    tx = ctx.tx
    for p in ctx.rng.choice(ctx.active_payers, size=n, replace=False):
        dev, os_ = ctx.main_device.loc[p]
        dest = ctx.rng.choice([w for w in C.WILAYAS if w != ctx.home[p]])
        day = ctx.pick_day(2, C.N_DAYS)
        # aucun paiement du payeur dans les 6 h precedant l'arrivee (temps de route)
        t = ctx.day_secs(day, 14, 20)
        prev = tx[(tx["payer_id"] == p) & (tx["secs"] < t)]["secs"]
        if len(prev) and t - int(prev.max()) < 6 * 3600:
            t = int(prev.max()) + 6 * 3600 + int(ctx.rng.uniform(0, 3600))
            if t >= day * DAY_S:
                continue
        for _ in range(int(ctx.rng.integers(2, 4))):
            m = ctx.rng.choice(ctx.by_wilaya[dest])
            mm = ctx.mer.loc[m]
            lat, lon = ctx.gps(mm["lat"], mm["lon"])
            ctx.row(secs=t, payer=p, merchant=m, amount=ctx.round_amount(float(ctx.payer_median[p]) * ctx.rng.uniform(0.5, 2)),
                    qr_type="dynamic", device=dev, os_=os_, lat=lat, lon=lon, hard="traveler")
            t += int(ctx.rng.uniform(1800, 3 * 3600))
            if t >= day * DAY_S:
                break


def new_popular_merchant(ctx: Ctx, n: int) -> None:
    for _ in range(n):
        w = ctx.rng.choice(list(C.WILAYAS))
        day = ctx.pick_day(3, C.N_DAYS)
        m = ctx.add_merchant(str(ctx.rng.choice(["boulangerie", "restauration", "alimentation"])), w,
                             (day - 1) * DAY_S - int(ctx.rng.uniform(1, 5) * DAY_S))
        mm = ctx.mer.loc[m]
        locals_ = ctx.users.loc[ctx.users["home_wilaya"] == w, "payer_id"]
        locals_ = locals_[locals_.isin(ctx.active_payers)].to_numpy()
        if len(locals_) < 10:
            continue
        for p in ctx.rng.choice(locals_, size=min(len(locals_), int(ctx.rng.integers(10, 26))), replace=False):
            dev, os_ = ctx.main_device.loc[p]
            lat, lon = ctx.gps(mm["lat"], mm["lon"])
            ctx.row(secs=ctx.day_secs(day, 8, 20), payer=p, merchant=m,
                    amount=ctx.round_amount(ctx.rng.uniform(150, 2500)), qr_type="static", device=dev, os_=os_,
                    lat=lat, lon=lon, hard="new_popular_merchant")


def inject(ctx: Ctx, counts: dict | None = None) -> None:
    c = dict(N_CASES, **(counts or {}))
    new_phone(ctx, c["new_phone"])
    small_burst_known(ctx, c["small_burst_known"])
    big_purchase(ctx, c["big_purchase"])
    traveler(ctx, c["traveler"])
    new_popular_merchant(ctx, c["new_popular_merchant"])
