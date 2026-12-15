@echo off
setlocal
set PYTHONUTF8=1
REM Diagnostic : versions installees + auto-controle du modele. A envoyer en cas de probleme.
if not exist "%~dp0\..\.venv\Scripts\activate.bat" (
  echo [QR Sentinel] Environnement absent : lancer d'abord scripts\install_backend.bat
  exit /b 1
)
call "%~dp0\..\.venv\Scripts\activate.bat"
cd /d "%~dp0\..\backend"
python -m scripts.check_model
python -m pip list
