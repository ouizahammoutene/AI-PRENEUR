"""Payeur : consultation du lien /pay/<jeton> et confirmation.

Le corps de confirmation ne contient que la cle d'idempotence et les signaux
(appareil, position). Tout autre champ (montant, commercant...) est IGNORE."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from ..deps import get_conn, get_user
from ..services import payment_service

router = APIRouter(prefix="/api/pay", tags=["pay"])


class ConfirmIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    idempotency_key: str
    device_id: Optional[str] = None
    device_os: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None


@router.get("/{token}")
def view(token: str, user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    return payment_service.view_payment_request(conn, user, token)


@router.post("/{token}/confirm")
def confirm(token: str, body: ConfirmIn, user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    return payment_service.confirm_payment(
        conn, user, token, body.idempotency_key,
        signals={"device_id": body.device_id, "device_os": body.device_os, "lat": body.lat, "lon": body.lon})
