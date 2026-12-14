@echo off
setlocal
set PYTHONUTF8=1
REM Test de bout en bout dans un navigateur (Playwright), ISOLE :
REM serveur dedie (port 8765) sur une base NEUVE et une COPIE de models\ dans un dossier temporaire.
REM La vraie base et le vrai dossier models\ ne sont jamais modifies (empreinte verifiee avant/apres).
REM Inutile de lancer start_demo.bat avant. Premiere fois : installe Playwright + Chromium (environ 150 Mo).
if not exist "%~dp0\..\.venv\Scripts\activate.bat" (
  echo [QR Sentinel] Environnement absent : lancer d'abord scripts\install_backend.bat
  exit /b 1
)
call "%~dp0\..\.venv\Scripts\activate.bat"
cd /d "%~dp0\.."
python -c "import playwright" 2>nul || (python -m pip install playwright && python -m playwright install chromium)
python e2e\run_isolated.py %*
