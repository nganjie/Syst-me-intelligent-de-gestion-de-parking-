@echo off
REM Lance l'application Parking intelligent (IASE Groupe 10), hors ligne.
title Parking intelligent - IASE Groupe 10 - ne pas fermer cette fenetre
cd /d "%~dp0"
if not exist "%~dp0python\python.exe" goto sans_python
set "YOLO_OFFLINE=1"
set "YOLO_CONFIG_DIR=%~dp0sorties\ultralytics"
set "KMP_DUPLICATE_LIB_OK=TRUE"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
"%~dp0python\python.exe" "%~dp0app\main.py"
pause
exit /b 0

:sans_python
echo Le Python portable est absent du dossier Programme\python.
echo Lancez d'abord outils\preparer_cle.bat sur un PC avec Internet.
pause
exit /b 1
