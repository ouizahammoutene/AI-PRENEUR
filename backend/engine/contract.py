"""Contrat de donnees partage (moteur, API, Lab, notebooks Colab).

Ne depend PAS de FastAPI : seulement pydantic. Voir docs/DATA_CONTRACT.md.
Regle anti-fuite : aucun champ de label (is_fraud, attack_family...) dans
Transaction ; les labels vivent dans des colonnes separees du dataset.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Decision(str, Enum):
    AUTHORIZE = "AUTHORIZE"
    REVIEW = "REVIEW"
    BLOCK = "BLOCK"


class QRType(str, Enum):
    STATIC = "static"
    DYNAMIC = "dynamic"


class AnalystVerdict(str, Enum):
    CONFIRMED_FRAUD = "CONFIRMED_FRAUD"
    LEGITIMATE = "LEGITIMATE"
    TRANSFERRED = "TRANSFERRED"


class Transaction(BaseModel):
    """Une transaction telle que connue AU MOMENT du paiement."""
    transaction_id: str
    timestamp: datetime
    payer_id: str
    merchant_id: str
    amount_centimes: int = Field(gt=0, strict=True)  # centimes de DZD, entier (jamais float)
    qr_type: QRType
    qr_age_s: Optional[float] = Field(default=None, ge=0)  # dynamique seulement
    device_id: Optional[str] = None
    device_os: Optional[str] = None
    payer_lat: Optional[float] = None
    payer_lon: Optional[float] = None
    merchant_lat: Optional[float] = None
    merchant_lon: Optional[float] = None
    merchant_category: Optional[str] = None
    qr_beneficiary_id: Optional[str] = None  # beneficiaire encode dans le QR (mismatch)
    merchant_account_id: Optional[str] = None  # compte enregistre du commercant (merchants.csv)

    @property
    def amount_dzd(self) -> float:
        """Montant en DZD, pour les FEATURES uniquement (jamais pour l'argent)."""
        return self.amount_centimes / 100


class Reason(BaseModel):
    code: str
    label: str
    weight: float = 0.0


class Explanation(BaseModel):
    reasons: list[Reason] = Field(default_factory=list)
    summary: str = ""


class ScoreResult(BaseModel):
    transaction_id: str
    score: float = Field(ge=0, le=1)
    decision: Decision
    explanation: Explanation
    model_version: str
    review_threshold: float
    block_threshold: float
    # Champs additifs (transparence du score, v1.1) : None si non disponibles.
    model_proba: Optional[float] = None           # probabilité brute du modèle (avant plancher des règles)
    rule_floor: Optional[list[str]] = None        # garde-fous qui ont imposé le plancher (vide : aucun)
    features: Optional[dict[str, Optional[float]]] = None   # valeurs des features au moment du scoring


class AnalystAction(BaseModel):
    alert_id: str
    verdict: AnalystVerdict
    analyst: str
    comment: str = ""
    timestamp: Optional[datetime] = None
