@echo off
rem FIC Control Tower - first-time setup (creates .venv and installs packages)
setlocal
cd /d "%~dp0"
echo [FIC Control Tower] 1/3 Checking Python
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (where python >nul 2>nul && set "PY=python")
if not defined PY (
  echo Python 3.11 - 3.13 is not installed. Install it from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH" during installation.
  pause
  exit /b 1
)
%PY% --version
echo [FIC Control Tower] 2/3 Creating virtual environment .venv
if not exist ".venv\Scripts\python.exe" (
  %PY% -m venv .venv
  if errorlevel 1 (
    echo Failed to create the virtual environment.
    pause
    exit /b 1
  )
)
echo [FIC Control Tower] 3/3 Installing packages - this can take 1-3 minutes
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo Package installation failed. Check your internet connection or proxy settings.
  pause
  exit /b 1
)
echo.
echo Setup complete. Double-click run_windows.bat to start the app.
pause
