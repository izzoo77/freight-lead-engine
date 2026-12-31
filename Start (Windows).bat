@echo off
REM Double-click this file to start Freight Lead Engine.
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 updater.py
  py -3 app.py
  goto end
)
where python >nul 2>nul
if %errorlevel%==0 (
  python updater.py
  python app.py
  goto end
)
echo Python 3 is needed (free). A download page will open.
echo Install it (tick "Add python.exe to PATH"), then double-click this file again.
start https://www.python.org/downloads/
:end
pause
