"""validate_dataset.py - Validations du dataset synthetique.

Usage depuis backend/ :
    python -m sim.validate_dataset --dir ../data/raw

Etape 1 : schema, types, NaN, timestamps, unicite, integrite referentielle, fuite d'etiquettes,
colonnes interdites, split, campagnes. Les controles propres aux fraudes (taux par split impose,
regression logistique de plausibilite) s'activent avec l'etape 2/3.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from sim import config as C
from sim.split import assign_split, day_index

EXPECTED_COLUMNS = {
    "transactions": ["tx_id", "timestamp", "payer_id", "merchant_id", "amount_dzd", "qr_type",
                     "qr_age_seconds", "beneficiary_account_id", "payer_device_id", "device_os",
                     "payer_lat", "payer_lon", "payer_wilaya", "data_origin"],
    "labels": ["tx_id", "is_fraud", "fraud_family", "attack_id", "hard_legit_type", "split", "label_source"],
    "merchants": ["merchant_id", "category", "wilaya", "lat", "lon", "created_at", "registered_account_id"],
    "users": ["payer_id", "home_wilaya", "account_created_at"],
}
LABEL_COLUMNS = {"is_fraud", "fraud_family", "attack_id", "hard_legit_type", "split", "label_source"}
# sous-chaines interdites dans TOUT nom de colonne (raccourcis PaySim, parametres latents)
FORBIDDEN_SUBSTRINGS = ("balance", "solde", "latent", "profile", "amount_mult", "hour_shift",
                        "habitual", "static_prob", "activity")
ALGERIA_LAT, ALGERIA_LON = (18.0, 38.0), (-9.0, 12.0)


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""


def dataframe_hash(df: pd.DataFrame) -> str:
    return hashlib.sha256(df.to_csv(index=False).encode("utf-8")).hexdigest()


def validate_dataset(tx, labels, merchants, users, cfg: C.SimConfig | None = None,
                     window_days: tuple[int, int] | None = None,
                     fraud_rate_range: tuple[float, float] | None = None) -> list[Check]:
    cfg = cfg or C.SimConfig()
    lo_day, hi_day = window_days or (1, cfg.n_days)
    out: list[Check] = []

    def add(name, ok, detail=""):
        out.append(Check(name, bool(ok), str(detail)))

    tables = {"transactions": tx, "labels": labels, "merchants": merchants, "users": users}

    # ---- schema ----
    for name, df in tables.items():
        add(f"schema_colonnes_{name}", list(df.columns) == EXPECTED_COLUMNS[name],
            f"attendu {EXPECTED_COLUMNS[name]}" if list(df.columns) != EXPECTED_COLUMNS[name] else "")
    bad = [(n, c) for n, df in tables.items() for c in df.columns
           if any(s in c.lower() for s in FORBIDDEN_SUBSTRINGS)]
    add("aucune_colonne_interdite_ni_latente", not bad, bad)
    add("aucune_etiquette_dans_transactions", not (LABEL_COLUMNS & set(tx.columns)),
        sorted(LABEL_COLUMNS & set(tx.columns)))
    if any(not c.ok for c in out):
        return out  # inutile d'aller plus loin si le schema est casse

    # ---- types et NaN ----
    num = pd.to_numeric(tx["amount_dzd"], errors="coerce")
    add("amount_entier_positif", num.notna().all() and (num == num.round()).all() and (num >= C.MIN_AMOUNT_DZD).all()
        and (num <= C.MAX_AMOUNT_DZD).all())
    add("qr_type_valide", tx["qr_type"].isin(["static", "dynamic"]).all())
    age = pd.to_numeric(tx["qr_age_seconds"], errors="coerce")
    static = tx["qr_type"] == "static"
    add("qr_age_present_ssi_dynamique", (age[static].isna().all()) and (age[~static].notna().all()))
    add("qr_age_dans_bornes", age[~static].between(*C.DYNAMIC_QR_AGE_CLIP_S).all())
    non_age = [c for c in tx.columns if c != "qr_age_seconds"]
    add("pas_de_nan_inattendu_transactions", not tx[non_age].isna().any().any(),
        tx[non_age].isna().sum()[lambda s: s > 0].to_dict())
    add("pas_de_nan_inattendu_users_merchants", not users.isna().any().any() and not merchants.isna().any().any())
    add("data_origin_synthetic", (tx["data_origin"] == C.DATA_ORIGIN).all() and (labels["label_source"] == C.LABEL_SOURCE).all())
    add("lat_lon_plausibles", tx["payer_lat"].between(*ALGERIA_LAT).all() and tx["payer_lon"].between(*ALGERIA_LON).all())
    add("wilayas_connues", tx["payer_wilaya"].isin(C.WILAYAS).all() and users["home_wilaya"].isin(C.WILAYAS).all())

    # ---- identifiants et integrite ----
    add("tx_id_unique", tx["tx_id"].is_unique)
    add("labels_alignes_sur_transactions", len(labels) == len(tx) and (labels["tx_id"].to_numpy() == tx["tx_id"].to_numpy()).all())
    add("payer_id_connus", tx["payer_id"].isin(users["payer_id"]).all())
    add("merchant_id_connus", tx["merchant_id"].isin(merchants["merchant_id"]).all())
    add("payer_id_users_uniques", users["payer_id"].is_unique and merchants["merchant_id"].is_unique)

    # ---- timestamps ----
    ts_ok = tx["timestamp"].str.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+01:00").all()
    add("timestamp_iso8601_heure_alger", ts_ok)
    if ts_ok:
        t = pd.to_datetime(tx["timestamp"].str[:19], format="%Y-%m-%dT%H:%M:%S")
        day = day_index(tx["timestamp"], cfg.start_date)
        add("timestamps_tries", t.is_monotonic_increasing)
        add("timestamps_dans_la_fenetre", day.between(lo_day, hi_day).all(), f"jours {lo_day}-{hi_day}")
        created = pd.to_datetime(users["account_created_at"].str[:19], format="%Y-%m-%dT%H:%M:%S")
        add("comptes_crees_avant_jour_1", (created < pd.Timestamp(cfg.start_date)).all())

        # ---- split ----
        if lo_day == 1:
            add("split_conforme_aux_jours", (labels["split"].to_numpy() == assign_split(day).to_numpy()).all())
            add("split_valeurs_valides", labels["split"].isin(["train", "val", "test"]).all())
        att = labels[labels["attack_id"].notna() & (labels["attack_id"] != "")]
        straddle = att.groupby("attack_id")["split"].nunique()
        add("aucune_campagne_a_cheval_sur_deux_splits", (straddle <= 1).all(), straddle[straddle > 1].to_dict())

    # ---- fraude ----
    add("is_fraud_binaire", labels["is_fraud"].isin([0, 1]).all())
    fam = labels["fraud_family"].fillna("")
    add("famille_ssi_fraude", ((labels["is_fraud"] == 1) == (fam != "")).all())
    hl = labels["hard_legit_type"].fillna("")
    add("legitime_difficile_jamais_fraude", (labels.loc[hl != "", "is_fraud"] == 0).all())
    from sim.fraud_holdout_families import HOLDOUT_FAMILIES
    hold = labels[fam.isin(HOLDOUT_FAMILIES)]
    add("familles_reservees_uniquement_en_test", hold["split"].eq("test").all(),
        hold["split"].value_counts().to_dict())
    if "created_at" in merchants and len(tx):
        first = tx.groupby("merchant_id")["timestamp"].min()
        created = merchants.set_index("merchant_id")["created_at"].reindex(first.index)
        add("commercants_crees_avant_leur_premier_paiement", (created < first).all())
    rates = labels.groupby("split")["is_fraud"].mean().round(4).to_dict()
    if fraud_rate_range is None:
        add("taux_fraude_par_split_(info)", True, rates)
    else:
        add("taux_fraude_par_split_dans_la_plage",
            all(fraud_rate_range[0] <= r <= fraud_rate_range[1] for r in rates.values()), rates)
    return out


def assert_valid(checks: list[Check]) -> None:
    failed = [c for c in checks if not c.ok]
    if failed:
        raise AssertionError("; ".join(f"{c.name} [{c.detail}]" for c in failed))


def load_dir(d: Path):
    return (pd.read_csv(d / "transactions.csv", keep_default_na=False, na_values=[""]),
            pd.read_csv(d / "labels.csv", keep_default_na=False, na_values=[""]).fillna(""),
            pd.read_csv(d / "merchants.csv"), pd.read_csv(d / "users.csv"))


def print_report(checks: list[Check]) -> None:
    for c in checks:
        print(f"[{'OK' if c.ok else 'ECHEC'}] {c.name}" + (f"  ->  {c.detail}" if c.detail else ""))
    n_ok = sum(c.ok for c in checks)
    print(f"\n{n_ok}/{len(checks)} controles reussis")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Valide un dossier de dataset synthetique")
    p.add_argument("--dir", type=Path, default=C.DATA_RAW)
    p.add_argument("--n-days", type=int, default=C.N_DAYS)
    a = p.parse_args(argv)
    tx, labels, merchants, users = load_dir(a.dir)
    checks = validate_dataset(tx, labels, merchants, users, C.SimConfig(n_days=a.n_days))
    print_report(checks)
    return 0 if all(c.ok for c in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
