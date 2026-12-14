@echo off
setlocal
set PYTHONUTF8=1
REM Test de bout en bout dans un navigateur (Playwright).
REM Prerequis : start_demo.bat lance dans une AUTRE fenetre, sur une base neuve (reset_demo.bat).
REM Premiere fois : installe Playwright et Chromium (telechargement d'environ 150 Mo).
REM ATTENTION : le test promeut puis restaure un modele dans le Lab (production revenue a v1 a la fin).
if not exist "%~dp0\..\.venv\Scripts\activate.bat" (
  echo [QR Sentinel] Environnement absent : lancer d'abord scripts\install_backend.bat
  exit /b 1
)
call "%~dp0\..\.venv\Scripts\activate.bat"
cd /d "%~dp0\.."
python -c "import playwright" 2>nul || (python -m pip install playwright && python -m playwright install chromium)
python e2e\e2e_demo.py --shots e2e\captures
