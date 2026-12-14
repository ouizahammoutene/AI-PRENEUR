@echo off
setlocal
set PYTHONUTF8=1
REM QR Sentinel - TOUT EN UN : installe si besoin, base neuve, Lab prepare, demo lancee.
cd /d "%~dp0\.."
if not exist ".venv\Scripts\activate.bat" (
  call "%~dp0install_backend.bat" || exit /b 1
)
call ".venv\Scripts\activate.bat"
cd backend
python -m scripts.seed_demo || exit /b 1
python -m scripts.run_lab --all || exit /b 1
start "" http://localhost:8000
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
