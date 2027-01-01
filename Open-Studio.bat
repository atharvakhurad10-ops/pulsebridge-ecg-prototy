@echo off
setlocal
cd /d "%~dp0"
title PulseBridge Studio - Simulator
python -B studio\serve.py
if errorlevel 1 pause
