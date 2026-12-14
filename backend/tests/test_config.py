"""Tests de config.py (etape 1). Lancer depuis backend/ : python -m pytest tests/test_config.py -q"""
from datetime import date

import pytest

from sim import config as cfg


def test_validate_config_passes():
    cfg.validate_config()


def test_calendar_lab_start_is_day_61():
    assert cfg.day_to_date(1) == date(2026, 9, 1)
    assert cfg.day_to_date(60) == date(2026, 10, 30)
    assert cfg.day_to_date(cfg.LAB_START_DAY) == date(2026, 10, 31)


def test_split_covers_days_without_gap_or_overlap():
    covered = []
    for lo, hi in cfg.SPLIT_DAYS.values():
        covered.extend(range(lo, hi + 1))
    assert covered == list(range(1, cfg.N_DAYS + 1))


def test_statuts_and_sources_are_consistent():
    docs = {s["document"] for s in cfg.SOURCES}
    assert len(docs) == 9
    for key, ref in cfg.REFERENCE_CONTEXT.items():
        assert ref["statut"] in cfg.STATUTS, key
        if ref["statut"] == cfg.STATUT_HYP:
            assert ref["source"]["document"] is None, key
        else:
            assert ref["source"]["document"] in docs, key


def test_derived_values_match_their_inputs():
    rc = cfg.REFERENCE_CONTEXT
    p = rc["comptes_mobile_particuliers_oct2026"]["valeur"]
    m = rc["comptes_mobile_commercants_oct2026"]["valeur"]
    q = rc["qr_interbancaire_transactions_oct2026"]["valeur"]
    assert rc["ratio_payeurs_commercants_mobile"]["valeur"] == pytest.approx(p / m, abs=0.005)
    assert rc["qr_tx_par_compte_particulier_par_mois"]["valeur"] == pytest.approx(q / p, abs=0.0005)


def test_fraud_rate_is_flagged_as_hypothesis():
    ref = cfg.REFERENCE_CONTEXT["taux_fraude"]
    assert ref["statut"] == cfg.STATUT_HYP and ref["valeur"] == 0.015


def test_weekend_is_friday_saturday():
    assert cfg.WEEKEND_WEEKDAYS == (4, 5)
    assert cfg.WEEKDAY_MULTIPLIER[4] < 1.0


def test_hour_weights_are_distributions():
    for cat in cfg.CATEGORIES:
        w = cfg.hour_weights(cat)
        assert len(w) == 24 and sum(w) == pytest.approx(1.0)


def test_amount_model_has_heavy_enough_tail():
    s = cfg.amount_summary(n=200_000)["global"]
    assert s["part_>=5x_habitude"] > 0.005    # une fraude "x5" reste plausible
    assert s["part_>=10x_habitude"] > 0.0005  # une fraude "x10" aussi
    assert 800 < s["moyenne"] < 4000


def test_default_density_is_documented_not_realistic():
    c = cfg.SimConfig()
    per_month = c.mean_tx_per_payer_day * 30
    assert per_month == pytest.approx(27.5, rel=0.01)
    real = cfg.REFERENCE_CONTEXT["qr_tx_par_compte_particulier_par_mois"]["valeur"]
    assert per_month / real > 100
    assert "NON realiste" in cfg.REFERENCE_CONTEXT["densite_simulee_tx_par_payeur_par_mois"]["traitement"]
