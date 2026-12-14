@echo off
REM Lance l'application Parking intelligent (IASE Groupe 10), hors ligne.
title Parking intelligent - IASE Groupe 10 - ne pas fermer cette fenetre
cd /d "%~dp0"
REM Choix de Python :
REM   1. le Python portable de la cle (Programme\python), prepare par outils\preparer_cle.bat ;
REM   2. sinon, le Python installe sur ce PC (mode developpement), s'il a les bibliotheques.
set PY=
if exist "%~dp0python\python.exe" set PY="%~dp0python\python.exe"
if defined PY goto python_trouve
python -c "import flask" >nul 2>&1
if not errorlevel 1 set PY=python
if not defined PY py -3 -c "import flask" >nul 2>&1
if not defined PY if not errorlevel 1 set PY=py -3
if not defined PY goto sans_python
echo.
echo  [Info] Python portable absent : utilisation du Python installe sur ce PC.
echo         Pour la cle du professeur (PC sans Python), lancez d'abord
echo         outils\preparer_cle.bat sur un PC avec Internet.
echo.
:python_trouve
set "YOLO_OFFLINE=1"
set "YOLO_CONFIG_DIR=%~dp0sorties\ultralytics"
set "KMP_DUPLICATE_LIB_OK=TRUE"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
%PY% "%~dp0app\main.py"
pause
exit /b 0

:sans_python
echo Aucun Python utilisable n'a ete trouve :
echo  - le Python portable est absent du dossier Programme\python ;
echo  - le Python de ce PC n'a pas les bibliotheques (pip install -r requirements.txt).
echo Pour la cle USB : lancez d'abord outils\preparer_cle.bat sur un PC avec Internet.
pause
exit /b 1
