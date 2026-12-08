@echo off
setlocal
cd /d "%~dp0"
title FIC Control Tower (mobile / LAN)
set PORT=8501

if not exist ".venv\Scripts\python.exe" (
  echo [ERROR] .venv not found. Run setup_windows.bat first.
  pause & exit /b 1
)
call ".venv\Scripts\activate.bat"

netstat -ano | findstr /R /C:":%PORT% .*LISTENING" >nul
if not errorlevel 1 (
  echo [ERROR] Port %PORT% is already in use. Close the other FIC window first.
  pause & exit /b 1
)

echo.
echo ============================================================
echo  Phone access (phone and PC must be on the SAME Wi-Fi)
echo  Open one of these addresses in the phone browser:
echo ============================================================
powershell -NoProfile -Command "Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' -and $_.PrefixOrigin -ne 'WellKnown' } | ForEach-Object { '   http://' + $_.IPAddress + ':%PORT%' }"
echo.
echo  If Windows Firewall asks, allow "Private networks".
echo  Anyone on this Wi-Fi can open the app while this window runs.
echo  Stop: press Ctrl+C in this window.
echo ============================================================
echo.

start "" /min powershell -NoProfile -Command "Start-Sleep 5; Start-Process 'http://localhost:%PORT%'"
python -m streamlit run app.py --server.address 0.0.0.0 --server.port %PORT% --server.headless true --browser.gatherUsageStats false
pause
