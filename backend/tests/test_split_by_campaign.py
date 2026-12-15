"""Dataset Phase 2 : validité, split temporel, campagnes non coupées, familles réservées au test."""
import pandas as pd

from app import config
from sim.fraud_holdout_families import HOLDOUT_FAMILIES
from sim.validate_dataset import load_dir, validate_dataset


def test_dataset_passes_all_checks():
    tx, labels, merchants, users = load_dir(config.RAW_DIR)
    checks = validate_dataset(tx, labels, merchants, users, fraud_rate_range=(0.005, 0.04))
    failed = [(c.name, c.detail) for c in checks if not c.ok]
    assert not failed, failed


def test_fraud_rate_and_families():
    lab = pd.read_csv(config.RAW_DIR / "labels.csv", keep_default_na=False)
    assert 0.01 <= lab["is_fraud"].mean() <= 0.02
    fams = set(lab.loc[lab.is_fraud == 1, "fraud_family"])
    assert len(fams) == 6 and set(HOLDOUT_FAMILIES) <= fams
    assert set(lab.loc[lab.fraud_family.isin(HOLDOUT_FAMILIES), "split"]) == {"test"}
    assert (lab.groupby("attack_id")["split"].nunique().drop("", errors="ignore") == 1).all()
    for fam in fams - set(HOLDOUT_FAMILIES):        # >= 3 attaques en validation et en test
        a = lab[lab.fraud_family == fam].groupby("split")["attack_id"].nunique()
        assert a.get("val", 0) >= 3 and a.get("test", 0) >= 3, (fam, a.to_dict())
    assert (lab.loc[lab.hard_legit_type != "", "is_fraud"] == 0).all()


def test_split_is_temporal():
    tx = pd.read_csv(config.RAW_DIR / "transactions.csv", usecols=["tx_id", "timestamp"])
    lab = pd.read_csv(config.RAW_DIR / "labels.csv", usecols=["tx_id", "split"])
    d = tx.merge(lab, on="tx_id")
    assert d.groupby("split")["timestamp"].max()["train"] < d.groupby("split")["timestamp"].min()["val"]
    assert d.groupby("split")["timestamp"].max()["val"] < d.groupby("split")["timestamp"].min()["test"]
