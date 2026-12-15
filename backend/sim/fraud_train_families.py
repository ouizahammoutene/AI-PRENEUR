"""fraud_train_families.py - Familles de fraude presentes dans TOUS les splits (apprises).

  static_qr_swap        QR statique detourne (autocollant) : beneficiaire != compte du commercant
  burst_new_device      CAS DIFFICILE OFFICIEL : rafale de petits paiements depuis un nouvel appareil
  mule_fanin            compte mule recent : beaucoup de payeurs differents en quelques heures
  unusual_amount        montant tres superieur aux habitudes du payeur (appareil connu)

Une attaque reste dans UNE journee (ou des jours du meme split) : jamais a cheval sur deux
splits. DONNEES SYNTHETIQUES : mecanismes plausibles, parametres = hypotheses d'equipe.
"""
from __future__ import annotations

import numpy as np

from sim import config as C
from sim.fraud_common import DAY_S, Ctx

N_ATTACKS = {"static_qr_swap": 35, "burst_new_device": 80, "mule_fanin": 14, "unusual_amount": 220}

# Paramètres par défaut (ceux du dataset principal). Le Lab peut les surcharger par scénario.
DEFAULTS = {
    "burst_new_device": {"n_tx": (5, 11), "amount_dzd": (200, 1500), "gap_s": (40, 480), "max_merchants": 3,
                         "amount_step": 50},
    "mule_fanin": {"victims": (15, 36), "amount_dzd": (3000, 25000), "window_h": 5.0},
    "unusual_amount": {"mult": (15, 40), "min_dzd": 8000, "night_prob": 0.3},
}


def _split_of_day(day: int) -> tuple[int, int]:
    for lo, hi in C.SPLIT_DAYS.values():
        if lo <= day <= hi:
            return lo, hi
    raise ValueError(day)


def static_qr_swap(ctx: Ctx, n: int) -> None:
    """Toutes les transactions QR statiques d'un commercant sur 1 a 3 jours sont deviees."""
    tx = ctx.tx
    static_m = tx.loc[tx["qr_type"] == "static", "merchant_id"].value_counts()
    cands = static_m[static_m >= 40].index.to_numpy()
    for k, d0 in enumerate(ctx.attack_days(n)):
        m = ctx.rng.choice(cands)
        lo, hi = _split_of_day(d0)
        d1 = min(hi, d0 + int(ctx.rng.integers(0, 3)))
        start = (d0 - 1) * DAY_S + int(ctx.rng.uniform(7, 12) * 3600)
        end = d1 * DAY_S
        sel = (tx["merchant_id"] == m) & (tx["qr_type"] == "static") & (tx["secs"] >= start) & \
              (tx["secs"] < end) & (tx["is_fraud"] == 0) & (tx["hard_legit_type"] == "")
        if sel.sum() == 0:
            continue
        acc = ctx.mule_account()
        tx.loc[sel, "beneficiary_account_id"] = acc
        tx.loc[sel, ["is_fraud", "fraud_family", "attack_id"]] = [1, "static_qr_swap", f"SQS{k:03d}"]


def burst_new_device(ctx: Ctx, n: int) -> None:
    """Compte vole : 5 a 10 petits paiements en quelques minutes depuis un appareil inconnu,
    chez des commercants locaux de la victime (position plausible : meme ville)."""
    P = ctx.p("burst_new_device", DEFAULTS["burst_new_device"])
    for k, day in enumerate(ctx.attack_days(n)):
        p = ctx.rng.choice(ctx.active_payers)
        dev, os_ = ctx.new_device()
        home = ctx.home[p]
        local = ctx.by_wilaya[home]
        merchants = ctx.rng.choice(local, size=int(ctx.rng.integers(1, P["max_merchants"] + 1)))
        t = ctx.day_secs(day, 8, 21)
        for _ in range(int(ctx.rng.integers(*P["n_tx"]))):
            if t >= day * DAY_S:
                break
            m = ctx.rng.choice(merchants)
            mm = ctx.mer.loc[m]
            lat, lon = ctx.gps(mm["lat"], mm["lon"])
            amt = ctx.round_amount(ctx.rng.uniform(*P["amount_dzd"]), P["amount_step"])
            ctx.row(secs=t, payer=p, merchant=m, amount=amt,
                    qr_type="dynamic" if ctx.rng.random() < 0.5 else "static", device=dev, os_=os_,
                    lat=lat, lon=lon, is_fraud=1, family="burst_new_device", attack=f"BND{k:03d}")
            t += int(ctx.rng.uniform(*P["gap_s"]))


def mule_fanin(ctx: Ctx, n: int) -> None:
    """Commercant mule cree recemment : 15 a 35 victimes differentes (arnaque), souvent d'autres
    wilayas, paient 3 000 a 25 000 DZD en quelques heures, avec leur propre appareil."""
    wilayas = list(C.WILAYAS)
    P = ctx.p("mule_fanin", DEFAULTS["mule_fanin"])
    for k, day in enumerate(ctx.attack_days(n, min_day=3)):
        created = (day - 1) * DAY_S - int(ctx.rng.uniform(1, 6) * DAY_S)
        w = ctx.rng.choice(wilayas)
        m = ctx.add_merchant(str(ctx.rng.choice(["services", "alimentation", "vetements"])), w, created)
        victims = ctx.rng.choice(ctx.active_payers, size=int(ctx.rng.integers(*P["victims"])), replace=False)
        t0 = ctx.day_secs(day, 9, 18) if P["window_h"] <= 5 else ctx.day_secs(day, 7, 9)
        for p in victims:
            t = min(t0 + int(ctx.rng.uniform(0, P["window_h"] * 3600)), day * DAY_S - 1)
            dev, os_ = ctx.main_device.loc[p]
            hw = C.WILAYAS[ctx.home[p]]
            lat, lon = ctx.gps(hw["lat"], hw["lon"], km=5.0)  # la victime paie depuis chez elle
            ctx.row(secs=t, payer=p, merchant=m, amount=ctx.round_amount(ctx.rng.uniform(*P["amount_dzd"]), 500),
                    qr_type="static", device=dev, os_=os_, lat=lat, lon=lon,
                    is_fraud=1, family="mule_fanin", attack=f"MFI{k:03d}")


def unusual_amount(ctx: Ctx, n: int) -> None:
    """Prise de controle sur l'appareil habituel : 1 a 2 paiements de 15 a 40 fois la mediane
    du payeur, chez un commercant nouveau pour lui, parfois la nuit."""
    P = ctx.p("unusual_amount", DEFAULTS["unusual_amount"])
    for k, day in enumerate(ctx.attack_days(n)):
        p = ctx.rng.choice(ctx.active_payers)
        dev, os_ = ctx.main_device.loc[p]
        med = float(ctx.payer_median[p])
        t = ctx.day_secs(day, 0, 5) if ctx.rng.random() < P["night_prob"] else ctx.day_secs(day, 9, 22)
        cands = ctx.merchants.loc[ctx.merchants["category"].isin(["vetements", "services", "alimentation"]),
                                  "merchant_id"].to_numpy()
        for _ in range(1 if ctx.rng.random() < 0.7 else 2):
            m = ctx.rng.choice(cands)
            mm = ctx.mer.loc[m]
            lat, lon = ctx.gps(mm["lat"], mm["lon"])
            amt = ctx.round_amount(max(float(P["min_dzd"]), med * ctx.rng.uniform(*P["mult"])), 500)
            ctx.row(secs=t, payer=p, merchant=m, amount=amt, qr_type="dynamic", device=dev, os_=os_,
                    lat=lat, lon=lon, is_fraud=1, family="unusual_amount", attack=f"UAM{k:03d}")
            t += int(ctx.rng.uniform(120, 1800))


FUNCS = {"static_qr_swap": static_qr_swap, "burst_new_device": burst_new_device,
         "mule_fanin": mule_fanin, "unusual_amount": unusual_amount}


def inject(ctx: Ctx, counts: dict | None = None) -> None:
    c = dict(N_ATTACKS, **(counts or {}))
    for fam in ("static_qr_swap", "burst_new_device", "mule_fanin", "unusual_amount"):  # ordre fixe (graine)
        if c.get(fam, 0) > 0:
            FUNCS[fam](ctx, c[fam])
