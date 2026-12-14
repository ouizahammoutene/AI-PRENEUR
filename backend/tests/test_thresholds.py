"""Deux seuils : décision, et choix sur la validation sous contraintes."""
import numpy as np

from engine.contract import Decision
from engine.thresholds import combined_severity, decision_from_score, select_thresholds


def test_decision_boundaries():
    assert decision_from_score(0.10, 0.3, 0.8) == Decision.AUTHORIZE
    assert decision_from_score(0.30, 0.3, 0.8) == Decision.REVIEW
    assert decision_from_score(0.80, 0.3, 0.8) == Decision.BLOCK


def test_combined_takes_most_severe():
    sev = combined_severity(np.array([0.1, 0.5, 0.9, 0.1]), np.array([0, 0, 0, 2]), 0.3, 0.8)
    assert sev.tolist() == [0, 1, 2, 2]


def test_select_respects_alert_budget_and_block_precision():
    rng = np.random.default_rng(1)
    y = (rng.random(20000) < 0.01).astype(int)
    p = np.clip(rng.normal(0.1, 0.08, 20000) + y * rng.uniform(0.2, 0.9, 20000), 0, 1)
    th = select_thresholds(p, np.zeros_like(y), y, max_alert_rate=0.02, block_min_precision=0.9)
    flag = p >= th["review_threshold"]
    assert flag.mean() <= 0.02 + 1e-9
    assert th["block_threshold"] >= th["review_threshold"]
    blk = p >= th["block_threshold"]
    assert blk.sum() == 0 or y[blk].mean() >= 0.9
