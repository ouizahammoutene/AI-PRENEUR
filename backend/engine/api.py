"""Façade du moteur. Signature stable : score_transaction(tx, state) -> ScoreResult.

Phase 2 : VRAI moteur (features sur le passé + XGBoost + règles), modèle de production
désigné par models/production.json. Sans modèle disponible : règles seules
(model_version='rules-only'). state=None -> aucun historique (ex. POST /score)."""
from __future__ import annotations

from typing import Any, Optional

from . import model_io, scoring
from .contract import Decision, ScoreResult, Transaction
from .feature_state import empty_state
from .thresholds import decision_from_score as _decision_from_score


def decision_from_score(score: float, review_threshold: float, block_threshold: float) -> Decision:
    return _decision_from_score(score, review_threshold, block_threshold)


def score_transaction(tx: Transaction, state: Optional[Any] = None) -> ScoreResult:
    return scoring.score(tx, state if state is not None else empty_state(), model_io.load_production())
