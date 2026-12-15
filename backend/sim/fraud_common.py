"""fraud_common.py - Outils partages par les familles de fraude et les legitimes difficiles.

Toutes les injections travaillent sur une table "brute" (secondes depuis le jour 1, indices
de commercants) puis generate.py reconvertit, trie et renumerote. DONNEES SYNTHETIQUES.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from sim import config as C

DAY_S = 86400


def split_days(name: str) -> tuple[int, int]:
    return C.SPLIT_DAYS[name]


def all_days() -> tuple[int, int]:
    return 1, C.N_DAYS


@dataclass
class Ctx:
    """Contexte d'injection : tables legitimes + index utiles (calcules une fois)."""
    tx: pd.DataFrame            # transactions legitimes, colonne 'secs' ajoutee
    merchants: pd.DataFrame
    users: pd.DataFrame
    rng: np.random.Generator
    new_rows: list = field(default_factory=list)
    new_merchants: list = field(default_factory=list)
    params: dict = field(default_factory=dict)          # surcharges de paramètres par famille (Lab)
    days_override: tuple | None = None                  # (lo, hi) : toutes les attaques dans cette fenêtre (Lab)
    _dev_counter: int = 0
    _acc_counter: int = 0

    def __post_init__(self):
        self.payer_median = self.tx.groupby("payer_id")["amount_dzd"].median()
        self.payer_count = self.tx.groupby("payer_id").size()
        self.active_payers = self.payer_count[self.payer_count >= 15].index.to_numpy()
        dev = self.tx.groupby(["payer_id", "payer_device_id", "device_os"]).size().reset_index(name="n")
        dev = dev.sort_values(["payer_id", "n"], ascending=[True, False]).drop_duplicates("payer_id")
        self.main_device = dev.set_index("payer_id")[["payer_device_id", "device_os"]]
        self.home = self.users.set_index("payer_id")["home_wilaya"]
        self.mer = self.merchants.set_index("merchant_id")
        nums = self.tx["payer_device_id"].str[1:].astype(int)
        self._dev_counter = int(nums.max()) + 1
        self.by_wilaya = {w: self.merchants.loc[self.merchants["wilaya"] == w, "merchant_id"].to_numpy()
                          for w in C.WILAYAS}
        self.fav_merchant = (self.tx.groupby(["payer_id", "merchant_id"]).size().reset_index(name="n")
                             .sort_values(["payer_id", "n"], ascending=[True, False])
                             .drop_duplicates("payer_id").set_index("payer_id")["merchant_id"])

    # -------------------------------------------------------------- identifiants
    def new_device(self) -> tuple[str, str]:
        d = f"D{self._dev_counter:06d}"
        self._dev_counter += 1
        os_ = "Android" if self.rng.random() < C.DEVICE_OS_PROBS["Android"] else "iOS"
        return d, os_

    def mule_account(self) -> str:
        self._acc_counter += 1
        return f"ACC_X{self._acc_counter:05d}"

    def add_merchant(self, category: str, wilaya: str, created_secs: int) -> str:
        mid = f"M{len(self.merchants) + len(self.new_merchants) + 1:05d}"
        w = C.WILAYAS[wilaya]
        lat = w["lat"] + self.rng.normal(0, C.MERCHANT_SPREAD_KM / 111.0)
        lon = w["lon"] + self.rng.normal(0, C.MERCHANT_SPREAD_KM / (111.0 * np.cos(np.radians(w["lat"]))))
        self.new_merchants.append({
            "merchant_id": mid, "category": category, "wilaya": wilaya,
            "lat": round(lat, 5), "lon": round(lon, 5),
            "created_secs": int(created_secs), "registered_account_id": f"ACC_{mid}",
        })
        self.mer.loc[mid] = pd.Series({"category": category, "wilaya": wilaya, "lat": round(lat, 5),
                                       "lon": round(lon, 5), "created_at": "",
                                       "registered_account_id": f"ACC_{mid}"})
        return mid

    # -------------------------------------------------------------- tirages
    def pick_day(self, lo: int, hi: int) -> int:
        return int(self.rng.integers(lo, hi + 1))

    def p(self, family: str, defaults: dict) -> dict:
        """Paramètres d'une famille : valeurs par défaut + surcharges du scénario (Lab)."""
        return {**defaults, **self.params.get(family, {})}

    def attack_days(self, n: int, min_day: int = 1) -> list[int]:
        """Jours d'attaque stratifies par split : au moins 3 attaques en validation et en test
        (sinon les metriques par famille reposent sur 1 ou 2 campagnes). Lab : fenêtre imposée."""
        if self.days_override:
            lo, hi = self.days_override
            return [self.pick_day(max(lo, min_day), hi) for _ in range(n)]
        (tl, th), (vl, vh), (sl, sh) = (C.SPLIT_DAYS[k] for k in ("train", "val", "test"))
        n_val = max(3, round(n * (vh - vl + 1) / C.N_DAYS))
        n_test = max(3, round(n * (sh - sl + 1) / C.N_DAYS))
        n_train = max(0, n - n_val - n_test)
        days = ([self.pick_day(max(tl, min_day), th) for _ in range(n_train)]
                + [self.pick_day(vl, vh) for _ in range(n_val)] + [self.pick_day(sl, sh) for _ in range(n_test)])
        self.rng.shuffle(days)
        return days

    def day_secs(self, day: int, h_lo: float = 8, h_hi: float = 21) -> int:
        return (day - 1) * DAY_S + int(self.rng.uniform(h_lo, h_hi) * 3600)

    def round_amount(self, x: float, step: int = 50) -> int:
        return int(np.clip(round(x / step) * step, C.MIN_AMOUNT_DZD, C.MAX_AMOUNT_DZD))

    def gps(self, lat: float, lon: float, km: float = C.GPS_NOISE_KM) -> tuple[float, float]:
        return (round(lat + self.rng.normal(0, km / 111.0), 5),
                round(lon + self.rng.normal(0, km / (111.0 * np.cos(np.radians(lat)))), 5))

    def dyn_age(self) -> int:
        a = np.exp(self.rng.normal(np.log(C.DYNAMIC_QR_AGE_MEDIAN_S), C.DYNAMIC_QR_AGE_SIGMA))
        return int(np.clip(round(a), *C.DYNAMIC_QR_AGE_CLIP_S))

    # -------------------------------------------------------------- ajout de ligne
    def row(self, *, secs, payer, merchant, amount, qr_type, device, os_, lat, lon,
            beneficiary=None, is_fraud=0, family="", attack="", hard="") -> None:
        m = self.mer.loc[merchant]
        self.new_rows.append({
            "secs": int(secs), "payer_id": payer, "merchant_id": merchant, "amount_dzd": int(amount),
            "qr_type": qr_type, "qr_age_seconds": self.dyn_age() if qr_type == "dynamic" else pd.NA,
            "beneficiary_account_id": beneficiary or m["registered_account_id"],
            "payer_device_id": device, "device_os": os_, "payer_lat": lat, "payer_lon": lon,
            "payer_wilaya": m["wilaya"], "data_origin": C.DATA_ORIGIN,
            "is_fraud": is_fraud, "fraud_family": family, "attack_id": attack, "hard_legit_type": hard,
        })


def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(np.minimum(1.0, a)))
