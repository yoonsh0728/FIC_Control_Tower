@echo off
rem ============================================================================
rem  FIC Control Tower - Windows setup (Windows 10 / 11)
rem  - checks for Python 3.11 - 3.13
rem  - creates the virtual environment .venv (kept if it already exists)
rem  - installs requirements.txt
rem  Never touches data\ (your database), .env or .streamlit\ settings.
rem  Full pip output is written to setup_log.txt.
rem ============================================================================
setlocal EnableExtensions
cd /d "%~dp0"
set "LOG=%~dp0setup_log.txt"
echo FIC Control Tower setup %DATE% %TIME% > "%LOG%"

echo.
echo [1/4] Looking for Python 3.11 - 3.13 ...
set "PY="
for %%V in (3.13 3.12 3.11) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>nul && set "PY=py -%%V"
  )
)
if not defined PY (
  python -c "import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,13) else 1)" >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo.
  echo [ERROR] Python 3.11, 3.12 or 3.13 was not found.
  echo         Install Python 3.12 from https://www.python.org/downloads/windows/
  echo         and tick "Add python.exe to PATH" on the first installer screen.
  echo         Then close this window and run setup_windows.bat again.
  where python >nul 2>nul && (echo         Found instead: & python --version)
  goto :fail
)
for /f "delims=" %%i in ('%PY% --version 2^>^&1') do set "PYVER=%%i"
echo       Using %PY%  (%PYVER%)
echo Python: %PY% %PYVER% >> "%LOG%"

echo.
echo [2/4] Virtual environment .venv ...
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,13) else 1)" >nul 2>nul
  if errorlevel 1 (
    echo [ERROR] The existing .venv uses an unsupported Python version.
    echo         Delete the .venv folder and run setup_windows.bat again. Your data is not in .venv.
    goto :fail
  )
  echo       Existing .venv kept.
) else (
  %PY% -m venv .venv >> "%LOG%" 2>&1
  if errorlevel 1 (
    echo [ERROR] Could not create the virtual environment. Details: setup_log.txt
    goto :fail
  )
  echo       Created .venv
)

echo.
echo [3/4] Installing packages from requirements.txt (1-5 minutes) ...
".venv\Scripts\python.exe" -m pip install --upgrade pip >> "%LOG%" 2>&1
".venv\Scripts\python.exe" -m pip install -r requirements.txt >> "%LOG%" 2>&1
if errorlevel 1 (
  echo.
  echo [ERROR] Package installation failed. Last lines of setup_log.txt:
  echo ------------------------------------------------------------------
  powershell -NoProfile -Command "Get-Content -Path '%LOG%' -Tail 25"
  echo ------------------------------------------------------------------
  echo  Common causes: no internet / company proxy, antivirus blocking, disk full.
  echo  Behind a proxy: set HTTPS_PROXY=http://proxy:port  then run setup again.
  goto :fail
)

echo.
echo [4/4] Checking the installation ...
".venv\Scripts\python.exe" -c "import streamlit, pandas, plotly, openpyxl, psycopg; print('      streamlit', streamlit.__version__, '/ pandas', pandas.__version__)" 2>> "%LOG%"
if errorlevel 1 (
  echo [ERROR] Packages were installed but could not be imported. Details: setup_log.txt
  goto :fail
)

if not exist "data" mkdir "data"
if not exist ".env" (
  echo       Note: no .env file - the app uses the local SQLite database. See .env.example for PostgreSQL.
) else (
  echo       Existing .env kept.
)
echo.
echo Setup complete. Start the app with run_windows.bat
echo.
pause
exit /b 0

:fail
echo.
echo Setup did not finish. Full log: %LOG%
pause
exit /b 1
