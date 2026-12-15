"""Préparation du déploiement Render (SQLite) : données du Lab précalculées et versionnées, render.yaml cohérent."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_lab_precomputed_data_present_and_readable():
    from scripts import precompute_lab
    assert precompute_lab.main(["--check"]) == 0      # aucun calcul : sinon pic ≈ 780 Mo sur une instance de 512 Mo


def test_render_blueprint_matches_project():
    y = (ROOT / "render.yaml").read_text(encoding="utf-8")
    for needle in ("runtime: python", "PYTHON_VERSION", "requirements-render.txt", "scripts.precompute_lab --check",
                   "scripts.seed_demo --db", "uvicorn app.main:app --host 0.0.0.0 --port \"$PORT\"", "healthCheckPath: /health",
                   "QRS_DB_PATH", "QRS_PUBLIC_BASE_URL"):
        assert needle in y, needle
    assert (ROOT / "backend" / "requirements-render.txt").exists()
    assert (ROOT / "frontend" / "dist" / "index.html").exists()
