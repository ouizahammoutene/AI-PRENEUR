@echo off
setlocal
set PYTHONUTF8=1
REM Recree la base de demo depuis data\raw\*.csv (efface backend\qr_sentinel.db).
REM A lancer avant chaque presentation. Arreter le serveur avant (Ctrl+C).
if not exist "%~dp0\..\.venv\Scripts\activate.bat" (
  echo [QR Sentinel] Environnement absent : lancer d'abord scripts\install_backend.bat
  exit /b 1
)
call "%~dp0\..\.venv\Scripts\activate.bat"
cd /d "%~dp0\..\backend"
python -m scripts.seed_demo
