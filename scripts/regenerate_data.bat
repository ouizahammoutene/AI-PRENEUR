@echo off
setlocal
set PYTHONUTF8=1
REM Regenere data\raw\*.csv (DONNEES SYNTHETIQUES, graine 42) et valide le jeu (33 controles).
if not exist "%~dp0\..\.venv\Scripts\activate.bat" (
  echo [QR Sentinel] Environnement absent : lancer d'abord scripts\install_backend.bat
  exit /b 1
)
call "%~dp0\..\.venv\Scripts\activate.bat"
cd /d "%~dp0\..\backend"
python -m sim.generate main --seed 42
