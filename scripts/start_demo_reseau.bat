@echo off
setlocal
set PYTHONUTF8=1
REM Demo accessible depuis un telephone du MEME reseau Wi-Fi (scan du QR).
REM Ouvrir la page commercant via l'adresse IP du PC (ex. http://192.168.1.20:8000) : le QR encode cette adresse.
REM ATTENTION : l'API devient visible sur le reseau local. Demo uniquement. Windows peut demander d'autoriser Python dans le pare-feu.
if not exist "%~dp0\..\.venv\Scripts\activate.bat" (
  echo [QR Sentinel] Environnement absent : lancer d'abord scripts\install_backend.bat
  exit /b 1
)
call "%~dp0\..\.venv\Scripts\activate.bat"
cd /d "%~dp0\..\backend"
if not exist "qr_sentinel.db" python -m scripts.seed_demo
echo Adresses IPv4 de ce PC :
ipconfig | findstr /i "IPv4"
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
