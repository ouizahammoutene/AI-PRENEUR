"""API FastAPI. Lancer depuis backend/ : uvicorn app.main:app --reload"""
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path

from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from engine.api import score_transaction

from .errors import ServiceError
from .routers import analyst, demo, lab, merchant, pay, wallet
from .schemas import ScoreResult, Transaction

app = FastAPI(title="QR Sentinel", version="0.1.0",
              description="Prototype de paiement QR avec détection de fraude. DONNÉES SYNTHÉTIQUES.")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],  # Vite
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ServiceError)
def service_error_handler(_: Request, exc: ServiceError) -> JSONResponse:
    return JSONResponse(status_code=exc.status, content={"code": exc.code, "message": exc.message})


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/score", response_model=ScoreResult)
def score(tx: Transaction) -> ScoreResult:
    return score_transaction(tx, state=None)


for r in (demo.router, merchant.router, pay.router, wallet.router, analyst.router, analyst.metrics_router, lab.router):
    app.include_router(r)


# ---- Frontend compilé (frontend/dist) servi par le même serveur, si présent ----
_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _DIST.exists():
    app.mount("/assets", StaticFiles(directory=_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith(("api/", "score", "health", "docs", "openapi")):
            return JSONResponse(status_code=404, content={"code": "NOT_FOUND", "message": "Introuvable."})
        f = (_DIST / full_path).resolve()
        if full_path and f.is_file() and _DIST in f.parents:
            return FileResponse(f)
        return FileResponse(_DIST / "index.html")
