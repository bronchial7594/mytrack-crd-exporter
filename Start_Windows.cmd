@echo off
setlocal
title My Track CRD Export

py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
if not errorlevel 1 goto run_py
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
if not errorlevel 1 goto run_python

echo.
echo Python 3.10 oder neuer wurde nicht gefunden.
echo Bitte Python von https://www.python.org/downloads/windows/ installieren.
echo Bei der Installation Tcl/Tk und den Python-Launcher mit installieren.
echo Danach diese Datei erneut starten.
echo Es werden keine zusaetzlichen Python-Pakete benoetigt.
echo.
pause
exit /b 1

:run_py
py -3 "%~dp0mytrack_export.py" --gui %*
goto finish

:run_python
python "%~dp0mytrack_export.py" --gui %*

:finish
if not errorlevel 1 exit /b 0
echo.
echo Das Tool konnte nicht gestartet werden. Fehlermeldung siehe oben.
pause
exit /b 1
