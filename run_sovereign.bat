@echo off
chcp 65001 >nul
cd /d "%~dp0"
title VenDetta v64.0 APEX OS - Auto Setup and EXE Launcher

REM Locate folder cleanly (no nested parentheses blocks!)
if exist "setup_and_build_exe.py" goto :FOUND_DIR
for /d %%D in ("%~dp0*") do if exist "%%~D\setup_and_build_exe.py" cd /d "%%~D"
if exist "setup_and_build_exe.py" goto :FOUND_DIR

echo [ERROR] setup_and_build_exe.py not found in %~dp0
echo         Make sure you extracted the ZIP archive first.
pause
exit /b 1

:FOUND_DIR
if /i "%~1"=="--rebuild" goto :RUN_SETUP
if not exist "dist\VenDetta\VenDetta.exe" goto :RUN_SETUP

REM v64.0 AUTO-VERSION CHECK: If extracted files are newer than built EXE, auto-rebuild seamlessly!
set "SRC_VER="
set "DST_VER="
if exist "engine_version.txt" set /p SRC_VER=<"engine_version.txt"
if exist "dist\VenDetta\engine_version.txt" set /p DST_VER=<"dist\VenDetta\engine_version.txt"
if not "%SRC_VER%"=="%DST_VER%" goto :AUTO_REBUILD_NEW_VER
goto :LAUNCH_EXE

:AUTO_REBUILD_NEW_VER
echo ========================================================================
echo    New VenDetta version detected (%SRC_VER%)! Auto-rebuilding EXE...
echo ========================================================================
goto :RUN_SETUP_REBUILD

:RUN_SETUP
set "EXTRA_ARGS=%*"
goto :FIND_PY

:RUN_SETUP_REBUILD
set "EXTRA_ARGS=--rebuild %*"
goto :FIND_PY

:FIND_PY
set "PY_CMD="
python --version >nul 2>&1
if not errorlevel 1 set "PY_CMD=python"
if not "%PY_CMD%"=="" goto :HAS_PYTHON

py -3 --version >nul 2>&1
if not errorlevel 1 set "PY_CMD=py -3"
if not "%PY_CMD%"=="" goto :HAS_PYTHON

echo [SETUP] Python is not installed yet! Attempting auto-install via winget...
where winget >nul 2>&1
if errorlevel 1 goto :NO_PYTHON
winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
echo.
echo [DONE] Python installed! Close this window and double-click START_VENDETTA.bat again.
pause
exit /b 0

:NO_PYTHON
echo [ERROR] Python 3.11+ is required. Download from: https://www.python.org/downloads/
pause
exit /b 1

:HAS_PYTHON
%PY_CMD% "setup_and_build_exe.py" %EXTRA_ARGS%
if errorlevel 1 goto :SETUP_FAILED
exit /b 0

:LAUNCH_EXE
echo ========================================================================
echo    Launching VenDetta v64.0 APEX OS Standalone EXE...
echo ========================================================================
start "" /D "%CD%\dist\VenDetta" "%CD%\dist\VenDetta\VenDetta.exe"
exit /b 0

:SETUP_FAILED
echo.
echo [ERROR] Setup stopped with an error above. Take a screenshot if you need help.
pause
exit /b 1
