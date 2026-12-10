@echo off
REM ======================================================================
REM  Preparation du programme portable - Parking intelligent (IASE G10)
REM  A lancer UNE SEULE FOIS, sur un PC Windows 10/11 x64 AVEC Internet.
REM  Resultat : Programme\python\ (Python 3.11 + bibliotheques) et
REM             Programme\models\ (YOLOv8n + EasyOCR).
REM  Ensuite, le dossier Programme fonctionne hors ligne (LANCER.bat).
REM ======================================================================
setlocal
title Preparation de la cle - Parking intelligent
cd /d "%~dp0.."
set "PROG=%CD%"
set "PYDIR=%PROG%\python"
set "PYVER=3.11.9"
set "PYTHONUTF8=1"
set "YOLO_CONFIG_DIR=%PROG%\sorties\ultralytics"
set "KMP_DUPLICATE_LIB_OK=TRUE"

echo ============================================================
echo  Preparation du programme portable - duree : 10 a 30 min
echo  Dossier : %PROG%
echo ============================================================

REM ---------- 1. Python portable (version embeddable officielle) ----------
if exist "%PYDIR%\python.exe" goto python_ok
echo.
echo [1/6] Telechargement de Python %PYVER% embeddable ...
curl.exe -L --fail -o "%TEMP%\python-embed.zip" "https://www.python.org/ftp/python/%PYVER%/python-%PYVER%-embed-amd64.zip"
if errorlevel 1 goto erreur
powershell -NoProfile -Command "Expand-Archive -Force '%TEMP%\python-embed.zip' '%PYDIR%'"
if errorlevel 1 goto erreur
:python_ok
echo [1/6] Python portable : OK

REM ---------- 2. Activer site-packages et rendre le paquet app importable ----------
REM  python311._pth : on decommente "import site" et on ajoute ".." (= dossier Programme)
powershell -NoProfile -Command "$f='%PYDIR%\python311._pth'; $c=@(Get-Content $f | ForEach-Object { $_ -replace '^#\s*import site','import site' }); if ($c -notcontains '..') { $c += '..' }; Set-Content -Path $f -Value $c -Encoding ASCII"
if errorlevel 1 goto erreur
echo [2/6] Configuration de python311._pth : OK

REM ---------- 3. pip ----------
"%PYDIR%\python.exe" -m pip --version >nul 2>&1
if not errorlevel 1 goto pip_ok
echo.
echo [3/6] Installation de pip ...
curl.exe -L --fail -o "%PYDIR%\get-pip.py" "https://bootstrap.pypa.io/get-pip.py"
if errorlevel 1 goto erreur
"%PYDIR%\python.exe" "%PYDIR%\get-pip.py" --no-warn-script-location
if errorlevel 1 goto erreur
del "%PYDIR%\get-pip.py"
:pip_ok
echo [3/6] pip : OK

REM ---------- 4. Bibliotheques (torch CPU, ultralytics, easyocr, flask...) ----------
echo.
echo [4/6] Installation des bibliotheques - environ 600 Mo, patience ...
"%PYDIR%\python.exe" -m pip install --no-warn-script-location -r "%PROG%\requirements.txt"
if errorlevel 1 goto erreur
echo [4/6] Bibliotheques : OK

REM ---------- 5. Runtime Visual C++ (necessaire a torch) ----------
REM  Copie des DLL a cote de python.exe : le PC du professeur n'a peut-etre pas
REM  le "Visual C++ Redistributable". On garde aussi l'installateur sur la cle.
for %%D in (msvcp140.dll msvcp140_1.dll msvcp140_2.dll vcruntime140.dll vcruntime140_1.dll concrt140.dll vcomp140.dll) do (
  if exist "%SystemRoot%\System32\%%D" if not exist "%PYDIR%\%%D" copy /y "%SystemRoot%\System32\%%D" "%PYDIR%\" >nul
)
if not exist "%PROG%\outils\vc_redist.x64.exe" curl.exe -L --fail -o "%PROG%\outils\vc_redist.x64.exe" "https://aka.ms/vs/17/release/vc_redist.x64.exe"
echo [5/6] Runtime Visual C++ : OK

REM ---------- 6. Modeles + verification ----------
echo.
echo [6/6] Telechargement des modeles ...
"%PYDIR%\python.exe" "%PROG%\outils\telecharger_modeles.py"
if errorlevel 1 goto erreur
echo.
"%PYDIR%\python.exe" "%PROG%\outils\verifier_installation.py"
echo.
echo ============================================================
echo  Termine. Copiez le dossier Programme sur la cle USB, puis
echo  testez LANCER.bat sur un autre PC, Wi-Fi coupe.
echo ============================================================
pause
exit /b 0

:erreur
echo.
echo *** ERREUR pendant la preparation. Verifiez la connexion Internet ***
echo *** puis relancez ce script : les etapes deja faites sont sautees. ***
pause
exit /b 1
