@echo off
setlocal
cd /d "%~dp0"
title PulseBridge Studio - Simulator
python -B studio\serve.py --port 8978
if errorlevel 1 pause
