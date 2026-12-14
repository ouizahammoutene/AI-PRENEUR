@echo off
setlocal
set PYTHONUTF8=1
REM Lance tous les tests backend (pytest). Resultat attendu : 114 passed.
if not exist "%~dp0\..\.venv\Scripts\activate.bat" (
  echo [QR Sentinel] Environnement absent : lancer d'abord scripts\install_backend.bat
  exit /b 1
)
call "%~dp0\..\.venv\Scripts\activate.bat"
cd /d "%~dp0\..\backend"
python -m pytest -q -rs
