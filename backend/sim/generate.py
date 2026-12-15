"""generate.py - Point d'entree en ligne de commande du generateur QR Sentinel.

DONNEES SYNTHETIQUES, non representatives statistiquement des transactions QR algeriennes.
Lancer TOUJOURS depuis le dossier backend/ :

    python -m sim.generate main --seed 42                  # dataset principal -> data/raw/
    python -m sim.generate demo                            # petit jeu de demo -> data/demo/
    python -m sim.generate lab-pack --family mule_fanin --param-set P1   # etape 3 (pas encore dispo)
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from sim import config as C
from sim.entities import build_world
from sim import fraud_holdout_families, fraud_train_families, hard_legit
from sim.fraud_common import Ctx
from sim.normal_behavior import INPUT_COLUMNS, generate_normal_transactions
from sim.split import assign_split, day_index
from sim.validate_dataset import dataframe_hash, print_report, validate_dataset


def build_dataset(cfg: C.SimConfig, with_fraud: bool = True, injector=None) -> dict[str, pd.DataFrame]:
    """Genere les 4 tables. Meme graine + memes parametres = memes octets.

    Etape 2 : injection de fraudes synthetiques (familles apprises + familles reservees au
    test) et de legitimes difficiles, voir docs/DATA_CARD.md."""
    ss = np.random.SeedSequence(cfg.seed)
    rng_world, rng_tx, rng_fraud = (np.random.default_rng(s) for s in ss.spawn(3))
    world = build_world(cfg, rng_world)
    tx = generate_normal_transactions(world, cfg, rng_tx)
    merchants = world.merchants
    for col, val in (("is_fraud", 0), ("fraud_family", ""), ("attack_id", ""), ("hard_legit_type", "")):
        tx[col] = val
    if with_fraud:
        tx, merchants = inject_all(tx, merchants, world.users, cfg, rng_fraud, injector)

    day = day_index(tx["timestamp"], cfg.start_date)
    labels = pd.DataFrame({
        "tx_id": tx["tx_id"],
        "is_fraud": tx["is_fraud"].astype(int),
        "fraud_family": tx["fraud_family"],
        "attack_id": tx["attack_id"],
        "hard_legit_type": tx["hard_legit_type"],
        "split": assign_split(day),
        "label_source": C.LABEL_SOURCE,
    })
    return {"transactions": tx[INPUT_COLUMNS], "labels": labels, "merchants": merchants, "users": world.users}


def _secs_to_iso(secs: np.ndarray, start) -> np.ndarray:
    base = np.datetime64(f"{start.isoformat()}T00:00:00")
    return np.char.add(np.datetime_as_string(base + secs.astype("timedelta64[s]"), unit="s"), "+01:00")


def default_injector(ctx: Ctx) -> None:
    hard_legit.inject(ctx)               # d'abord : modifie des lignes existantes (nouveau telephone)
    fraud_train_families.inject(ctx)
    fraud_holdout_families.inject(ctx)   # jours de test uniquement


def inject_all(tx: pd.DataFrame, merchants: pd.DataFrame, users: pd.DataFrame, cfg: C.SimConfig,
               rng: np.random.Generator, injector=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    base = pd.Timestamp(cfg.start_date)
    tx = tx.copy()
    tx["secs"] = ((pd.to_datetime(tx["timestamp"].str[:19]) - base).dt.total_seconds()).astype(np.int64)
    ctx = Ctx(tx=tx, merchants=merchants, users=users, rng=rng)
    (injector or default_injector)(ctx)
    new = pd.DataFrame(ctx.new_rows)
    allr = pd.concat([ctx.tx, new], ignore_index=True)
    allr = allr.sort_values("secs", kind="stable").reset_index(drop=True)
    allr["timestamp"] = _secs_to_iso(allr["secs"].to_numpy(), cfg.start_date)
    allr["tx_id"] = [f"T{i + 1:07d}" for i in range(len(allr))]
    allr["qr_age_seconds"] = pd.array(allr["qr_age_seconds"], dtype="Int64")
    allr["amount_dzd"] = allr["amount_dzd"].astype(np.int64)
    if ctx.new_merchants:
        nm = pd.DataFrame(ctx.new_merchants)
        nm["created_at"] = _secs_to_iso(nm["created_secs"].to_numpy(), cfg.start_date)
        merchants = pd.concat([merchants, nm[list(merchants.columns)]], ignore_index=True)
    return allr, merchants


def write_dataset(ds: dict[str, pd.DataFrame], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, df in ds.items():
        df.to_csv(out_dir / f"{name}.csv", index=False)


def _config_from_args(a) -> C.SimConfig:
    return C.SimConfig(seed=a.seed, n_payers=a.n_payers, n_merchants=a.n_merchants,
                       n_days=a.n_days, start_date=date.fromisoformat(a.start_date),
                       target_transactions=a.target_tx)


def cmd_main(a) -> int:
    cfg = _config_from_args(a)
    ds = build_dataset(cfg)
    out_dir = Path(a.out_dir)
    write_dataset(ds, out_dir)
    tx = ds["transactions"]
    print(f"DONNEES SYNTHETIQUES - generateur v{C.SIM_VERSION} - graine {cfg.seed}")
    print(f"{len(tx):,} transactions | {cfg.n_payers} payeurs | {cfg.n_merchants} commercants | {cfg.n_days} jours")
    lab = ds["labels"]
    print(f"fraudes : {int(lab.is_fraud.sum()):,} ({lab.is_fraud.mean():.2%}) | legitimes difficiles : {int((lab.hard_legit_type != '').sum()):,}")
    print(lab[lab.is_fraud == 1].groupby(["fraud_family", "split"]).size().unstack(fill_value=0).to_string())
    print(f"montant moyen {tx['amount_dzd'].mean():.0f} DZD, mediane {tx['amount_dzd'].median():.0f} DZD")
    print(f"sha256(transactions) = {dataframe_hash(tx)[:16]}...")
    print(f"fichiers ecrits dans : {out_dir.resolve()}")
    checks = validate_dataset(ds["transactions"], ds["labels"], ds["merchants"], ds["users"], cfg=cfg,
                              fraud_rate_range=(0.005, 0.04))
    print_report(checks)
    return 0 if all(c.ok for c in checks) else 1


def cmd_lab_pack(a) -> int:
    print("lab-pack : disponible a l'etape 3 (familles hold-out, param_set P1/P2/P3).", file=sys.stderr)
    return 2


def _add_size_args(p, *, payers, merchants, target, out):
    p.add_argument("--seed", type=int, default=C.DEFAULT_SEED)
    p.add_argument("--n-payers", type=int, default=payers)
    p.add_argument("--n-merchants", type=int, default=merchants)
    p.add_argument("--n-days", type=int, default=C.N_DAYS)
    p.add_argument("--target-tx", type=int, default=target)
    p.add_argument("--start-date", default=C.START_DATE.isoformat())
    p.add_argument("--out-dir", default=str(out))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m sim.generate", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)

    pm = sub.add_parser("main", help="dataset principal (data/raw/)")
    _add_size_args(pm, payers=2000, merchants=300, target=110_000, out=C.DATA_RAW)
    pm.set_defaults(func=cmd_main)

    pd_ = sub.add_parser("demo", help="petit jeu de demonstration (data/demo/)")
    _add_size_args(pd_, payers=300, merchants=60, target=12_000, out=C.REPO_ROOT / "data" / "demo")
    pd_.set_defaults(func=cmd_main)

    pl = sub.add_parser("lab-pack", help="lab pack hold-out (etape 3)")
    pl.add_argument("--family", choices=["mule_fanin", "slow_small_payments_stealth", "qr_beneficiary_mismatch"])
    pl.add_argument("--param-set", choices=["P1", "P2", "P3"])
    pl.add_argument("--seed", type=int, default=C.DEFAULT_SEED)
    pl.set_defaults(func=cmd_lab_pack)
    return p


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
