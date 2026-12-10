@echo off
REM Verifie que tout est pret (bibliotheques, modeles, systeme expert, vision hors ligne).
cd /d "%~dp0"
set "YOLO_OFFLINE=1"
set "YOLO_CONFIG_DIR=%~dp0sorties\ultralytics"
set "KMP_DUPLICATE_LIB_OK=TRUE"
set "PYTHONUTF8=1"
"%~dp0python\python.exe" "%~dp0outils\verifier_installation.py"
pause
