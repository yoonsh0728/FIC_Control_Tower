@echo off
rem FIC Control Tower - start the app (open http://localhost:8501)
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup_windows.bat first.
  pause
  exit /b 1
)
echo Starting FIC Control Tower. If the browser does not open, go to http://localhost:8501
echo Phone on the same Wi-Fi: use the "Network URL" shown below.
echo Press Ctrl+C in this window to stop.
".venv\Scripts\python.exe" -m streamlit run app.py --server.port 8501
pause
