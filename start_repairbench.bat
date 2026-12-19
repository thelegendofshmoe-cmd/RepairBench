@echo off
REM Starts RepairBench. The first run sets up its own Python packages (a minute or two).
cd /d "%~dp0"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python 3 is not installed on this computer.
  echo Get it from https://www.python.org/downloads/ and tick "Add python.exe to PATH" during setup, then run this again.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo Setting up RepairBench for the first time...
  %PY% -m venv .venv
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 (
  echo Could not install the libzim package. Check the internet connection and run this again.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" run.py %*
pause
