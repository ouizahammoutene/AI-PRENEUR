"""Connexion de demo, profil, cas difficile officiel."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ..deps import get_conn, get_user
from ..services import auth_service, demo_service

router = APIRouter(prefix="/api", tags=["demo"])


class LoginIn(BaseModel):
    user_id: str


class HardCaseIn(BaseModel):
    merchant_id: Optional[str] = None


@router.get("/demo/accounts")
def demo_accounts(conn=Depends(get_conn)) -> list[dict]:
    return auth_service.list_demo_accounts(conn)


@router.post("/demo/login")
def demo_login(body: LoginIn, conn=Depends(get_conn)) -> dict:
    return auth_service.demo_login(conn, body.user_id)


@router.get("/me")
def me(user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    return auth_service.me(conn, user)


@router.post("/demo/hard-case")
def hard_case(body: Optional[HardCaseIn] = None, user=Depends(get_user), conn=Depends(get_conn)) -> dict:
    return demo_service.run_hard_case(conn, user, merchant_id=body.merchant_id if body else None)
