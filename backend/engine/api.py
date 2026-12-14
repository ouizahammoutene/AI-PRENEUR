"""Facade du moteur. VERSION FACTICE (etape 0) : ne regarde que le montant.

La signature de score_transaction ne changera pas avec le vrai moteur.
"""
from __future__ import annotations

from typing import Any, Optional

from .contract import Decision, Explanation, Reason, ScoreResult, Transaction

MODEL_VERSION = "stub-0.0"
REVIEW_THRESHOLD = 0.30
BLOCK_THRESHOLD = 0.80

STUB_REVIEW_AMOUNT_DZD = 20_000
STUB_BLOCK_AMOUNT_DZD = 100_000


def decision_from_score(
    score: float,
    review_threshold: float = REVIEW_THRESHOLD,
    block_threshold: float = BLOCK_THRESHOLD,
) -> Decision:
    """score >= block -> BLOCK ; score >= review -> REVIEW ; sinon AUTHORIZE."""
    if score >= block_threshold:
        return Decision.BLOCK
    if score >= review_threshold:
        return Decision.REVIEW
    return Decision.AUTHORIZE


def score_transaction(tx: Transaction, state: Optional[Any] = None) -> ScoreResult:
    """Score une transaction. `state` : historique (inutilise par le factice)."""
    if tx.amount_dzd >= STUB_BLOCK_AMOUNT_DZD:
        score, reason = 0.95, Reason(code="AMOUNT_VERY_HIGH", label="Montant tres eleve (>= 100 000 DZD)", weight=0.95)
    elif tx.amount_dzd >= STUB_REVIEW_AMOUNT_DZD:
        score, reason = 0.50, Reason(code="AMOUNT_HIGH", label="Montant eleve (>= 20 000 DZD)", weight=0.50)
    else:
        score, reason = 0.05, Reason(code="AMOUNT_NORMAL", label="Montant courant", weight=0.05)
    return ScoreResult(
        transaction_id=tx.transaction_id,
        score=score,
        decision=decision_from_score(score),
        explanation=Explanation(reasons=[reason], summary="Moteur factice : montant uniquement."),
        model_version=MODEL_VERSION,
        review_threshold=REVIEW_THRESHOLD,
        block_threshold=BLOCK_THRESHOLD,
    )
