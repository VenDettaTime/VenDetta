@echo off
chcp 65001 >nul
cd /d "%~dp0"
title VenDetta Engine v24.0 Builder (Ultra-Light 1ms Go Engine)
taskkill /F /IM SovereignEngine.exe >nul 2>&1
taskkill /F /IM NetMonSvc.exe >nul 2>&1

for %%D in ("web\images" "web\scripts" "web\sounds" "web\styles" "web\ao-bin-dumps") do (
    if not exist "%%~D" mkdir "%%~D"
    if not exist "%%~D\empty.txt" echo placeholder> "%%~D\empty.txt"
)

set CGO_ENABLED=1
go build -tags prod -trimpath -ldflags="-s -w -buildid=" -o SovereignEngine.exe ./cmd/radar
if errorlevel 1 (
    echo [FAILED] Build failed. Check Go and GCC installation.
    pause
    exit /b 1
)
echo ====================================================================
echo   BUILD SUCCESS! VenDetta Engine (SovereignEngine.exe) v24.0 (Port 19777) READY!
echo ====================================================================
pause
