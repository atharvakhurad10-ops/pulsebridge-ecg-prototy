@echo off
setlocal
cd /d "%~dp0"
title PulseBridge - Simulation only
set "PY=backend\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\Downloads\ecg-platform-run\backend\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -u demo.py
if errorlevel 1 pause
