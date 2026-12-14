"""API FastAPI (etape 0). Lancer depuis backend/ : uvicorn app.main:app --reload"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from engine.api import score_transaction

from .schemas import ScoreResult, Transaction

app = FastAPI(title="QR Sentinel", version="0.0.1")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],  # Vite
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/score", response_model=ScoreResult)
def score(tx: Transaction) -> ScoreResult:
    return score_transaction(tx, state=None)
