"""Contrat du dataset synthétique figé (data/raw) : schéma des 4 CSV et empreintes SHA-256.

Si ce test échoue après une régénération ou une modification des CSV, c'est VOULU : le modèle,
les métriques (docs/METRICS.md), les captures et le script de démo correspondent à ce dataset
précis. Toute régénération doit être décidée explicitement (puis réentraîner et mettre à jour
les empreintes ci-dessous et le manifeste).
"""
import hashlib
import re

import pandas as pd
import pytest

from app import config

RAW = config.RAW_DIR

COLUMNS = {
    "transactions.csv": ["tx_id", "timestamp", "payer_id", "merchant_id", "amount_dzd", "qr_type", "qr_age_seconds",
                         "beneficiary_account_id", "payer_device_id", "device_os", "payer_lat", "payer_lon",
                         "payer_wilaya", "data_origin"],
    "labels.csv": ["tx_id", "is_fraud", "fraud_family", "attack_id", "hard_legit_type", "split", "label_source"],
    "merchants.csv": ["merchant_id", "category", "wilaya", "lat", "lon", "created_at", "registered_account_id"],
    "users.csv": ["payer_id", "home_wilaya", "account_created_at"],
}
ROWS = {"transactions.csv": 113_217, "labels.csv": 113_217, "merchants.csv": 320, "users.csv": 2_000}
SHA256 = {
    "transactions.csv": "646079edf787db0ffc859a35593832cbe181184da180d1611f33858ba5058904",
    "labels.csv": "acb08b26e4df65b444ebe9ec8a550a3505c249b026fafbe30f0fb047519f5b4a",
    "merchants.csv": "94fa016baeb63cc6c8173854f418310a0dffb078978ff54aa1f4d8a74925ddb6",
    "users.csv": "ed138946b8dd49b35f948acbe0a1ffa0abb8e26cd18f430b8f6e4e440d6d5ac4",
}
TS = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+01:00$")


@pytest.fixture(scope="module")
def tables():
    return {name: pd.read_csv(RAW / name, keep_default_na=False, dtype=str) for name in COLUMNS}


@pytest.mark.parametrize("name", list(COLUMNS))
def test_columns_and_row_counts(tables, name):
    assert list(tables[name].columns) == COLUMNS[name]
    assert len(tables[name]) == ROWS[name]


@pytest.mark.parametrize("name", list(SHA256))
def test_frozen_sha256(name):
    digest = hashlib.sha256((RAW / name).read_bytes()).hexdigest()
    assert digest == SHA256[name], f"{name} a changé : le dataset n'est plus celui des métriques publiées"


def test_transactions_types_and_values(tables):
    tx = tables["transactions.csv"]
    assert tx["tx_id"].is_unique
    assert tx["timestamp"].str.match(TS).all()
    amounts = tx["amount_dzd"].astype(int)            # DZD entiers (convertis en centimes au chargement)
    assert (amounts > 0).all() and tx["amount_dzd"].str.fullmatch(r"\d+").all()
    assert set(tx["qr_type"]) == {"static", "dynamic"}
    dyn = tx["qr_type"] == "dynamic"
    assert (tx.loc[dyn, "qr_age_seconds"] != "").all() and (tx.loc[~dyn, "qr_age_seconds"] == "").all()
    assert set(tx["data_origin"]) == {"synthetic"}
    assert not {"is_fraud", "fraud_family", "attack_id", "hard_legit_type", "split", "label_source"} & set(tx.columns)


def test_labels_consistent_with_transactions(tables):
    tx, lab = tables["transactions.csv"], tables["labels.csv"]
    assert set(lab["tx_id"]) == set(tx["tx_id"])
    assert set(lab["is_fraud"]) == {"0", "1"}
    assert set(lab["split"]) == {"train", "val", "test"}
    fraud = lab["is_fraud"] == "1"
    assert (lab.loc[fraud, "fraud_family"] != "").all() and (lab.loc[~fraud, "fraud_family"] == "").all()


def test_reference_tables(tables):
    m, u, tx = tables["merchants.csv"], tables["users.csv"], tables["transactions.csv"]
    assert m["merchant_id"].is_unique and m["registered_account_id"].is_unique
    assert u["payer_id"].is_unique
    assert set(tx["merchant_id"]) <= set(m["merchant_id"])
    assert set(tx["payer_id"]) <= set(u["payer_id"])
    assert m["created_at"].str.match(TS).all() and u["account_created_at"].str.match(TS).all()
