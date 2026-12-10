@echo off
chcp 65001 >nul
cd /d "%~dp0"
title VenDetta v64.0 - Clean Reset Cache and Old Data

echo ========================================================================
echo    VENDETTA v64.0 - CLEAN RESET (WIPE STALE CACHES AND OLD DATA)
echo ========================================================================
echo.
set "PY_CMD=python"
python --version >nul 2>&1
if errorlevel 1 set "PY_CMD=py -3"

echo [1/3] Closing running VenDetta processes...
taskkill /F /IM VenDetta.exe >nul 2>&1
taskkill /F /IM SovereignEngine.exe >nul 2>&1

echo [2/3] Cleaning stale caches, nav_cache, calibration, logs and old settings...
%PY_CMD% sovereign_cleaner.py --force --version=64.0.0

echo [3/3] Clean reset complete! Launching VenDetta fresh...
call "%~dp0START_VENDETTA.bat"
exit /b 0
