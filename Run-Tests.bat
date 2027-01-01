@echo off
setlocal
cd /d "%~dp0"
title PulseBridge - Continuous software tests
python -B studio\loop.py
if errorlevel 1 pause
