"""Lab (analyste uniquement). Séparé du flux de paiement ; ne promeut jamais automatiquement."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ..deps import get_conn, get_user
from ..services.auth_service import require_role

router = APIRouter(prefix="/api/lab", tags=["lab"])


class CandidateIn(BaseModel):
    review_threshold: float
    block_threshold: float
    floor_rules: list[str] = []


class RunIn(BaseModel):
    scenario: str
    candidate: Optional[CandidateIn] = None


class HumanIn(BaseModel):
    approved_by: str
    confirm: bool = False


class RestoreIn(HumanIn):
    version: str


@router.get("/scenarios")
def scenarios(user=Depends(get_user)) -> dict:
    require_role(user, "analyst")
    from engine import rules as R
    from lab import registry
    from engine import model_io
    prod = model_io.load_production()
    return {"scenarios": registry.list_scenarios(), "rules": list(R.ALL_RULES),
            "policy_rules": list(R.POLICY_RULES),
            "production": None if prod is None else {
                "version": prod["version"], "review_threshold": prod["review_threshold"],
                "block_threshold": prod["block_threshold"], "floor_rules": prod["floor_rules"],
                "derived_from": prod.get("derived_from")}}


@router.get("/runs")
def runs(user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    from lab import registry
    return registry.list_runs(conn, user)


@router.post("/runs")
def create(body: RunIn, user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    from lab import registry
    return registry.create_run(conn, user, body.scenario, body.candidate.model_dump() if body.candidate else None)


@router.get("/runs/{run_id}")
def get(run_id: int, user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    from lab import registry
    return registry.get_run(conn, user, run_id)


@router.post("/runs/{run_id}/promote")
def promote(run_id: int, body: HumanIn, user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    from lab import registry
    return registry.promote(conn, user, run_id, body.approved_by, body.confirm)


@router.post("/restore")
def restore(body: RestoreIn, user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    from lab import registry
    return registry.restore(conn, user, body.version, body.approved_by, body.confirm)
