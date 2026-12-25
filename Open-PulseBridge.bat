@echo off
setlocal
cd /d "%~dp0"
title PulseBridge - Device dashboard - Ctrl+C to stop
echo Starting the laptop receiver. This window stays open while you use PulseBridge.
set "PY=backend\.venv\Scripts\python.exe"
if not exist "%PY%" python -m venv backend\.venv
if not exist "%PY%" goto failed
"%PY%" -c "import fastapi,uvicorn,pydantic,dotenv,websockets" 2>nul
if errorlevel 1 (
  "%PY%" -m pip install -r backend\requirements.txt
  if errorlevel 1 goto failed
)
"%PY%" -u launch.py
if not errorlevel 1 exit /b 0
:failed
echo Unable to start. Check Python 3.11+, Node.js LTS and the error above.
pause
exit /b 1
