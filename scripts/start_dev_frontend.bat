@echo off
setlocal
set PYTHONUTF8=1
REM Mode developpement : Vite sur http://localhost:5173 (lancer start_backend.bat avant).
cd /d "%~dp0\..\frontend"
if not exist node_modules call npm install --no-audit --no-fund
call npm run dev
