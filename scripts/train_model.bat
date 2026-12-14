@echo off
setlocal
set PYTHONUTF8=1
REM Re-entraine XGBoost + baseline (environ 15 s), choisit les seuils (validation), evalue (test).
REM La PROMOTION en production est une decision humaine : votre nom est enregistre.
if not exist "%~dp0\..\.venv\Scripts\activate.bat" (
  echo [QR Sentinel] Environnement absent : lancer d'abord scripts\install_backend.bat
  exit /b 1
)
call "%~dp0\..\.venv\Scripts\activate.bat"
cd /d "%~dp0\..\backend"
set /p NOM=Nom de la personne qui valide la promotion (vide = candidat seulement) : 
if "%NOM%"=="" (python -m scripts.train_v1) else (python -m scripts.train_v1 --promote-by "%NOM%")
echo Relancer scripts\reset_demo.bat pour enregistrer le modele dans la base de demo.
