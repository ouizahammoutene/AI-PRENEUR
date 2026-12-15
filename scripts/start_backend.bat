@echo off
setlocal
set PYTHONUTF8=1
REM Mode developpement : API seule sur http://127.0.0.1:8000 (doc : /docs), rechargement automatique.
if not exist "%~dp0\..\.venv\Scripts\activate.bat" (
  echo [QR Sentinel] Environnement absent : lancer d'abord scripts\install_backend.bat
  exit /b 1
)
call "%~dp0\..\.venv\Scripts\activate.bat"
cd /d "%~dp0\..\backend"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
