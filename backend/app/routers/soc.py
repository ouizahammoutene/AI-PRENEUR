"""Security Operations Center : lecture seule, rôle analyste (contrôlé dans soc_service)."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends

from ..deps import get_conn, get_user
from ..services import soc_service as svc

router = APIRouter(prefix="/api/soc", tags=["soc"])


@router.get("/overview")
def overview(periode: str = "tout", user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    return svc.overview(conn, user, periode)


@router.get("/feed")
def feed(since: Optional[str] = None, limit: int = 40, user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    return svc.feed(conn, user, since, limit)


@router.get("/alerts")
def alerts(statut: str = "OPEN", niveau: Optional[str] = None, periode: str = "tout", limit: int = 50,
           user=Depends(get_user), conn=Depends(get_conn)) -> list[dict]:
    return svc.priority_alerts(conn, user, statut, niveau, periode, limit)


@router.get("/analytics")
def analytics(user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    return svc.analytics(conn, user)
