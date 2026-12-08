@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo [FIC Control Tower] 1/3 Python 확인
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% --version || (echo Python 3.11 이상을 설치하세요: https://www.python.org/downloads/ & pause & exit /b 1)
echo [FIC Control Tower] 2/3 가상환경 생성 (.venv)
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv || (echo 가상환경 생성 실패 & pause & exit /b 1)
echo [FIC Control Tower] 3/3 패키지 설치
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt || (echo 패키지 설치 실패 & pause & exit /b 1)
echo.
echo 설치 완료. run_windows.bat 을 실행하세요.
pause
