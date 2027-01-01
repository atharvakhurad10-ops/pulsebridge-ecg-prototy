@echo off
setlocal
cd /d "%~dp0"
title PulseBridge - Synthetic bench only
python -B flash_bench.py %*
pause
