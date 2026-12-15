@echo off
setlocal
set PYTHONUTF8=1
REM Lab : rejoue les 7 scenarios (environ 1 minute) et les enregistre ; visible dans la page Lab.
REM Ne promeut jamais de modele (promotion = humain, dans la page Lab).
if not exist "%~dp0\..\.venv\Scripts\activate.bat" (
  echo [QR Sentinel] Environnement absent : lancer d'abord scripts\install_backend.bat
  exit /b 1
)
call "%~dp0\..\.venv\Scripts\activate.bat"
cd /d "%~dp0\..\backend"
python -m scripts.run_lab --all %*
