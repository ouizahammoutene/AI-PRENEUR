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
from sim.normal_behavior import generate_normal_transactions
from sim.split import assign_split, day_index
from sim.validate_dataset import dataframe_hash, print_report, validate_dataset


def build_dataset(cfg: C.SimConfig) -> dict[str, pd.DataFrame]:
    """Genere les 4 tables. Meme graine + memes parametres = memes octets."""
    ss = np.random.SeedSequence(cfg.seed)
    rng_world, rng_tx = (np.random.default_rng(s) for s in ss.spawn(2))
    world = build_world(cfg, rng_world)
    tx = generate_normal_transactions(world, cfg, rng_tx)

    day = day_index(tx["timestamp"], cfg.start_date)
    labels = pd.DataFrame({
        "tx_id": tx["tx_id"],
        "is_fraud": 0,                # etape 1 : aucune fraude (etape 2)
        "fraud_family": "",
        "attack_id": "",
        "hard_legit_type": "",
        "split": assign_split(day),
        "label_source": C.LABEL_SOURCE,
    })
    return {"transactions": tx, "labels": labels, "merchants": world.merchants, "users": world.users}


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
    print(f"montant moyen {tx['amount_dzd'].mean():.0f} DZD, mediane {tx['amount_dzd'].median():.0f} DZD")
    print(f"sha256(transactions) = {dataframe_hash(tx)[:16]}...")
    print(f"fichiers ecrits dans : {out_dir.resolve()}")
    checks = validate_dataset(ds["transactions"], ds["labels"], ds["merchants"], ds["users"], cfg=cfg)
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
