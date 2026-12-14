"""Fixtures communes : base de demo construite UNE fois depuis les CSV, copiee par test."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


@pytest.fixture(scope="session")
def seeded_template(tmp_path_factory):
    from scripts.seed_demo import seed
    path = tmp_path_factory.mktemp("tpl") / "template.db"
    info = seed(path, quiet=True)
    from app import db
    c = db.connect(path)
    c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    c.close()
    return path, info["demo"]


@pytest.fixture
def db_path(seeded_template, tmp_path, monkeypatch):
    src, _ = seeded_template
    dst = tmp_path / "test.db"
    shutil.copy(src, dst)
    from app import config
    monkeypatch.setattr(config, "DB_PATH", dst)
    return dst


@pytest.fixture
def demo(seeded_template):
    return seeded_template[1]


@pytest.fixture
def conn(db_path):
    from app import db
    c = db.connect(db_path)
    yield c
    c.close()


@pytest.fixture
def stub_engine(monkeypatch):
    """Isole les tests de MÉCANIQUE de paiement du modèle : moteur factice de la Phase 1
    (< 20 000 DZD AUTHORIZE, >= 20 000 REVIEW, >= 100 000 BLOCK)."""
    from engine import stub
    from app.services import engine_runtime
    monkeypatch.setattr(engine_runtime, "score", lambda tx, state: stub.score_transaction(tx, state))
    try:
        import app.main as main
        monkeypatch.setattr(main, "score_transaction", stub.score_transaction)
    except ImportError:  # FastAPI absent
        pass
    return stub


@pytest.fixture(scope="session")
def raw_tables():
    from engine.feature_pipeline import load_raw
    from app import config
    return load_raw(config.RAW_DIR)


@pytest.fixture(scope="session")
def offline_features(raw_tables):
    """Table de features hors ligne du dataset complet (calculée une fois)."""
    from engine.feature_pipeline import build_feature_table
    tx, m, u = raw_tables
    F, txs = build_feature_table(tx, m, u, keep_transactions=True)
    return F, txs
