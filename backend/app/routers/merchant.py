"""Commercant : creation de demande de paiement (QR dynamique), suivi, historique."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from ..deps import get_conn, get_user
from ..services import payment_service

router = APIRouter(prefix="/api/merchant", tags=["merchant"])


class PaymentRequestIn(BaseModel):
    model_config = ConfigDict(strict=True)
    amount_centimes: int = Field(gt=0)


@router.post("/payment-requests")
def create_request(body: PaymentRequestIn, user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    return payment_service.create_payment_request(conn, user, body.amount_centimes)


@router.get("/payment-requests/{token}")
def request_status(token: str, user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    return payment_service.merchant_request_status(conn, user, token)


@router.get("/payments")
def payments(limit: int = 100, user=Depends(get_user), conn=Depends(get_conn)) -> list[dict]:
    return payment_service.merchant_payments(conn, user, limit)
