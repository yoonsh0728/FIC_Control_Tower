@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo 먼저 setup_windows.bat 을 실행하세요.
  pause
  exit /b 1
)
echo FIC Control Tower 를 시작합니다. 브라우저가 열리지 않으면 http://localhost:8501 로 접속하세요.
echo 종료: 이 창에서 Ctrl+C
".venv\Scripts\python.exe" -m streamlit run app.py --server.port 8501
pause
