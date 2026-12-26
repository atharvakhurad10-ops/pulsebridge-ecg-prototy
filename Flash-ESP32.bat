@echo off
setlocal
cd /d "%~dp0"
python flash_prebuilt.py %*
pause
