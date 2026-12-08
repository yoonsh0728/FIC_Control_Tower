@echo off
rem ============================================================================
rem  FIC Control Tower - start the app
rem  Opens http://localhost:8501 in your browser. Stop with Ctrl+C in this window.
rem  Settings: .env (optional, see .env.example). Data: data\fic_control_tower.db
rem ============================================================================
setlocal EnableExtensions
cd /d "%~dp0"
if not exist ".venv\Scripts\activate.bat" (
  echo [ERROR] .venv not found. Run setup_windows.bat first.
  pause
  exit /b 1
)
call ".venv\Scripts\activate.bat"
python -c "import streamlit" >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Streamlit is not installed in .venv. Run setup_windows.bat again.
  pause
  exit /b 1
)
set "PORT=8501"
netstat -ano | findstr /R /C:":%PORT% .*LISTENING" >nul 2>nul && (
  echo [ERROR] Port %PORT% is already in use - FIC Control Tower may already be running.
  echo         Open http://localhost:%PORT% or close the other window first.
  pause
  exit /b 1
)
echo.
echo  FIC Control Tower is starting ...
echo  Browser: http://localhost:%PORT%   (opens automatically)
echo  Stop:    press Ctrl+C in this window, then close it.
echo.
rem Open the browser a few seconds after the server starts (headless mode avoids Streamlit's first-run e-mail prompt)
start "" /min powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 5; Start-Process 'http://localhost:%PORT%'"
python -m streamlit run app.py --server.address localhost --server.port %PORT% --server.headless true --browser.serverAddress localhost --browser.gatherUsageStats false
echo.
echo FIC Control Tower stopped.
pause
