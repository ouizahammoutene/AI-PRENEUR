"""Anti-fuite : aucun label n'entre dans le moteur."""
import shutil

import pandas as pd
import pytest

from engine.contract import Transaction
from engine.feature_pipeline import FORBIDDEN_INPUT_COLUMNS, build_feature_table, load_raw
from engine.features import FEATURE_NAMES

LABELISH = ("fraud", "label", "attack", "hard_legit", "split", "verdict")


def test_transaction_contract_has_no_label_field():
    assert not any(any(w in f for w in LABELISH) for f in Transaction.model_fields)


def test_feature_names_have_no_label():
    assert not any(any(w in f for w in LABELISH) for f in FEATURE_NAMES)


def test_pipeline_refuses_label_columns(raw_tables):
    tx, m, u = raw_tables
    for col in FORBIDDEN_INPUT_COLUMNS:
        bad = tx.head(50).assign(**{col: 0})
        with pytest.raises(ValueError):
            build_feature_table(bad, m, u)


def test_features_do_not_need_labels_file(tmp_path, raw_tables):
    """Le pipeline tourne sans labels.csv et donne les mêmes features."""
    from app import config
    for name in ("transactions.csv", "merchants.csv", "users.csv"):
        shutil.copy(config.RAW_DIR / name, tmp_path / name)
    tx, m, u = load_raw(tmp_path)
    sub = tx.head(3000)
    a = build_feature_table(sub, m, u)
    tx0, m0, u0 = raw_tables
    b = build_feature_table(tx0.head(3000), m0, u0)
    pd.testing.assert_frame_equal(a, b)
