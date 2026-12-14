@echo off
setlocal
set PYTHONUTF8=1
REM Rejoue le cas difficile (rafale depuis un nouvel appareil) en ligne de commande, avec les raisons.
if not exist "%~dp0\..\.venv\Scripts\activate.bat" (
  echo [QR Sentinel] Environnement absent : lancer d'abord scripts\install_backend.bat
  exit /b 1
)
call "%~dp0\..\.venv\Scripts\activate.bat"
cd /d "%~dp0\..\backend"
python -m scripts.demo_hard_case
