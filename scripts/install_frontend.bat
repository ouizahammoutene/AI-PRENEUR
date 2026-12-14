@echo off
setlocal
set PYTHONUTF8=1
REM Recompile frontend\dist (Node.js 20+). Inutile pour la demo : dist est deja fourni.
cd /d "%~dp0\..\frontend"
where npm >nul 2>nul || (echo [QR Sentinel] Node.js introuvable : installer Node.js 20 LTS depuis nodejs.org & exit /b 1)
call npm install --no-audit --no-fund || goto :err
call npm run build || goto :err
echo [QR Sentinel] Frontend compile dans frontend\dist.
exit /b 0
:err
echo [QR Sentinel] ERREUR pendant la compilation du frontend.
exit /b 1
