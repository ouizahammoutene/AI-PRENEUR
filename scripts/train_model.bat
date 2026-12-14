@echo off
setlocal
set PYTHONUTF8=1
REM Re-entraine XGBoost + baseline (environ 15 s), choisit les seuils (validation), evalue (test).
REM La PROMOTION en production est une decision humaine : votre nom est enregistre.
REM ATTENTION : le dataset et le modele v1 sont FIGES (MANIFEST_SHA256.json). Reentrainer ECRASE
REM models\qrs_xgboost_v1.joblib, models\metrics_v1.json, docs\METRICS.md et, en cas de promotion,
REM models\production.json avec sa section "configurations" (garde-fous v1.1 retenus par l'equipe).
REM Ne le lancer QUE sur decision explicite de l'equipe. Retour en arriere : git checkout -- models docs
if not exist "%~dp0\..\.venv\Scripts\activate.bat" (
  echo [QR Sentinel] Environnement absent : lancer d'abord scripts\install_backend.bat
  exit /b 1
)
echo.
echo   ********************************************************************
echo   *  ATTENTION : MODELE ET DATASET FIGES                              *
echo   *  Reentrainer peut ECRASER models\production.json et la section    *
echo   *  "configurations" : les 3 garde-fous bloquants retenus seraient   *
echo   *  perdus, les chiffres de METRICS, de la demo et des captures      *
echo   *  ne correspondraient plus. Les tests le signaleront.              *
echo   ********************************************************************
echo.
set "CONFIRME="
set /p CONFIRME=Taper REENTRAINER en majuscules pour continuer (autre chose = annuler) : 
if not "%CONFIRME%"=="REENTRAINER" (
  echo Annule : rien n'a ete modifie.
  exit /b 0
)
call "%~dp0\..\.venv\Scripts\activate.bat"
cd /d "%~dp0\..\backend"
set /p NOM=Nom de la personne qui valide la promotion (vide = candidat seulement) : 
if "%NOM%"=="" (python -m scripts.train_v1) else (python -m scripts.train_v1 --promote-by "%NOM%")
echo Relancer scripts\reset_demo.bat pour enregistrer le modele dans la base de demo.
