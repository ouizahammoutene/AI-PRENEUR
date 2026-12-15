"""Analyste : 403 pour tout autre rôle (contrôlé dans les services)."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ..deps import get_conn, get_user
from ..services import analyst_service as svc

router = APIRouter(prefix="/api/analyst", tags=["analyst"])
metrics_router = APIRouter(prefix="/api/metrics", tags=["metrics"])


class VerdictIn(BaseModel):
    verdict: str
    comment: str = Field(default="", max_length=1000)


@router.get("/queue")
def queue(user=Depends(get_user), conn=Depends(get_conn)) -> list[dict]:
    return svc.review_queue(conn, user)


@router.get("/transactions")
def transactions(decision: Optional[str] = None, status: Optional[str] = None, source: str = "live",
                 payer_id: Optional[str] = None, merchant_id: Optional[str] = None,
                 date_from: Optional[str] = None, date_to: Optional[str] = None,
                 limit: int = 100, offset: int = 0, user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    return svc.list_transactions(conn, user, decision=decision, status=status, source=source, payer_id=payer_id,
                                 merchant_id=merchant_id, date_from=date_from, date_to=date_to,
                                 limit=limit, offset=offset)


@router.get("/payments/{payment_id}")
def payment(payment_id: str, user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    return svc.payment_detail(conn, user, payment_id)


@router.post("/alerts/{alert_id}/verdict")
def verdict(alert_id: int, body: VerdictIn, user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    return svc.record_verdict(conn, user, alert_id, body.verdict, body.comment)


@router.get("/reports")
def reports(user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    return svc.reports(conn, user)


@router.get("/audit")
def audit(action: Optional[str] = None, limit: int = 200, user=Depends(get_user), conn=Depends(get_conn)) -> list[dict]:
    return svc.audit_log(conn, user, action, limit)


@metrics_router.get("/model")
def model(user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    return svc.model_metrics(conn, user)


# ---- Investigation Center : traçabilité et relations (lecture seule)
from ..services import investigation_service as inv  # noqa: E402


@router.get("/payments/{payment_id}/timeline")
def payment_timeline(payment_id: str, user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    return inv.timeline(conn, user, payment_id)


@router.get("/graph")
def graph(type: str, id: str, limit: int = inv.MAX_NEIGHBOURS, user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    return inv.graph(conn, user, type, id, limit)


@router.get("/entities")
def entities(q: str = "", user=Depends(get_user), conn=Depends(get_conn)) -> list[dict]:
    return inv.search_entities(conn, user, q)
