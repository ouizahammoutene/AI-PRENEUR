@echo off
setlocal
set PYTHONUTF8=1
REM Remplit le tableau de bord par le vrai flux de paiement (environ 80 paiements : 60 ordinaires + scenarios).
REM Option : demo_traffic.bat --simulate-verdicts (verdicts SIMULES, comptes a part).
if not exist "%~dp0\..\.venv\Scripts\activate.bat" (
  echo [QR Sentinel] Environnement absent : lancer d'abord scripts\install_backend.bat
  exit /b 1
)
call "%~dp0\..\.venv\Scripts\activate.bat"
cd /d "%~dp0\..\backend"
python -m scripts.demo_traffic %*
