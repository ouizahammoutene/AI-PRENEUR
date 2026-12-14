#!/usr/bin/env bash
# QR Sentinel - demo sous Linux / macOS (equivalent de start_demo.bat). Depuis la racine du projet.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install -r requirements.txt; }
cd backend
[ -f qr_sentinel.db ] || ../.venv/bin/python -m scripts.seed_demo
exec ../.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
