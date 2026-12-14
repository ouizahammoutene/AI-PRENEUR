@echo off
setlocal
set PYTHONUTF8=1
REM QR Sentinel - installation (Python 3.10 a 3.13, 64 bits). Depuis n'importe quel dossier.
REM Cree .venv, installe les dependances, cree la base de demo (historique decale a hier).
cd /d "%~dp0\.."
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (where python >nul 2>nul && set "PY=python")
if not defined PY (
  echo [QR Sentinel] Python introuvable. Installer Python 3.12 depuis python.org en cochant "Add python.exe to PATH".
  exit /b 1
)
%PY% -c "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)"
if errorlevel 1 (
  echo [QR Sentinel] Version de Python non supportee : installer Python 3.10, 3.11, 3.12 ou 3.13, 64 bits.
  %PY% --version
  exit /b 1
)
if not exist ".venv\Scripts\activate.bat" (
  echo [QR Sentinel] Creation de l'environnement .venv ...
  %PY% -m venv .venv || goto :err
)
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip || goto :err
python -m pip install -r requirements.txt || goto :err
cd backend
echo [QR Sentinel] Auto-controle du modele sur cette machine ...
python -m scripts.check_model
if errorlevel 1 goto :retrain
goto :seed
:retrain
echo.
echo [QR Sentinel] Le modele fourni ne redonne pas les memes scores avec vos versions de bibliotheques.
echo Il faut le reentrainer localement, meme recette, environ 15 secondes.
set /p NOM=Nom de la personne qui valide ce reentrainement, vide pour passer : 
if "%NOM%"=="" goto :skipretrain
python -m scripts.train_v1 --promote-by "%NOM% - reentrainement local" || goto :err
python -m scripts.check_model || goto :err
goto :seed
:skipretrain
echo [QR Sentinel] ATTENTION : reentrainement ignore. Lancer plus tard scripts\train_model.bat.
:seed
python -m scripts.seed_demo || goto :err
echo.
echo [QR Sentinel] Installation terminee.
echo   Tests   : scripts\run_tests.bat
echo   Demo    : scripts\start_demo.bat   puis http://localhost:8000
exit /b 0
:err
echo [QR Sentinel] ERREUR pendant l'installation (voir les messages ci-dessus).
exit /b 1
