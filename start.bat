@echo off
cd /d "%~dp0"
title Phor store

set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY python --version >nul 2>&1 && set "PY=python"
if not defined PY (
  echo Python is not installed. Get it from https://www.python.org/downloads/
  echo During setup, tick "Add python.exe to PATH". Then run start.bat again.
  pause
  exit /b 1
)
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))"
if errorlevel 1 (
  echo This store needs Python 3.10 or newer. Get it from https://www.python.org/downloads/
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo First run: setting things up. This needs internet and can take a minute or two.
  %PY% -m venv .venv
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import django, PIL" >nul 2>&1
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" manage.py setup_store
if errorlevel 1 goto failed

echo.
echo   Store:  http://127.0.0.1:8000/
echo   Admin:  http://127.0.0.1:8000/admin/
echo   Keep this window open. Press Ctrl+C to stop the store.
echo.
start "" /min cmd /c "timeout /t 4 >nul & start http://127.0.0.1:8000/"
".venv\Scripts\python.exe" manage.py runserver
pause
exit /b 0

:failed
echo.
echo Setup stopped. The message above says why.
pause
exit /b 1
