from __future__ import annotations

from fastapi import APIRouter, Depends

from ..deps import get_conn, get_user
from ..services import payment_service

router = APIRouter(prefix="/api/wallet", tags=["wallet"])


@router.get("/history")
def history(limit: int = 100, user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    return payment_service.wallet_history(conn, user, limit)
