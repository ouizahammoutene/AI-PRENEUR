@echo off
setlocal
set PYTHONUTF8=1
REM QR Sentinel - demo complete (API + interface) sur http://localhost:8000. Ctrl+C pour arreter.
if not exist "%~dp0\..\.venv\Scripts\activate.bat" (
  echo [QR Sentinel] Environnement absent : lancer d'abord scripts\install_backend.bat
  exit /b 1
)
call "%~dp0\..\.venv\Scripts\activate.bat"
cd /d "%~dp0\..\backend"
if not exist "..\frontend\dist\index.html" (
  echo [QR Sentinel] frontend\dist absent : lancer scripts\install_frontend.bat, Node.js requis.
  exit /b 1
)
if not exist "qr_sentinel.db" python -m scripts.seed_demo
start "" http://localhost:8000
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
