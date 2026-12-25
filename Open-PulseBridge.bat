@echo off
setlocal
cd /d "%~dp0"
title PulseBridge - keep this window open
set "PY=backend\.venv\Scripts\python.exe"
if not exist "%PY%" python -m venv backend\.venv
if not exist "%PY%" goto failed
"%PY%" -c "import fastapi,uvicorn,pydantic,dotenv,websockets" 2>nul
if errorlevel 1 "%PY%" -m pip install -r backend\requirements.txt
if errorlevel 1 goto failed
"%PY%" launch.py
if not errorlevel 1 exit /b 0
:failed
echo Could not launch. Check Python 3.11+ and Node.js LTS, then review the error above.
pause
exit /b 1
