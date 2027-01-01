@echo off
setlocal
cd /d "%~dp0"
title PulseBridge Studio - Polar H10
python -B studio\serve.py --port 8976 --polar
if errorlevel 1 pause
