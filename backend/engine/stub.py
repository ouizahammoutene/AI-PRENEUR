"""Moteur FACTICE de la Phase 1 (montant seul). Conservé UNIQUEMENT pour les tests de
sécurité du paiement, qui doivent produire AUTHORIZE / REVIEW / BLOCK à la demande,
indépendamment du modèle. N'est plus branché en production."""
from __future__ import annotations

from typing import Any, Optional

from .contract import Explanation, Reason, ScoreResult, Transaction
from .thresholds import decision_from_score

MODEL_VERSION = "stub-0.0"
REVIEW_THRESHOLD, BLOCK_THRESHOLD = 0.30, 0.80
STUB_REVIEW_AMOUNT_CENTIMES = 20_000 * 100
STUB_BLOCK_AMOUNT_CENTIMES = 100_000 * 100


def score_transaction(tx: Transaction, state: Optional[Any] = None) -> ScoreResult:
    if tx.amount_centimes >= STUB_BLOCK_AMOUNT_CENTIMES:
        score, reason = 0.95, Reason(code="AMOUNT_VERY_HIGH", label="Montant très élevé (>= 100 000 DZD)", weight=0.95)
    elif tx.amount_centimes >= STUB_REVIEW_AMOUNT_CENTIMES:
        score, reason = 0.50, Reason(code="AMOUNT_HIGH", label="Montant élevé (>= 20 000 DZD)", weight=0.50)
    else:
        score, reason = 0.05, Reason(code="AMOUNT_NORMAL", label="Montant courant", weight=0.05)
    return ScoreResult(transaction_id=tx.transaction_id, score=score,
                       decision=decision_from_score(score, REVIEW_THRESHOLD, BLOCK_THRESHOLD),
                       explanation=Explanation(reasons=[reason], summary="Moteur factice : montant uniquement."),
                       model_version=MODEL_VERSION, review_threshold=REVIEW_THRESHOLD, block_threshold=BLOCK_THRESHOLD)
