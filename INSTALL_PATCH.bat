@echo off
chcp 65001 >nul
cd /d "%~dp0"
title VenDetta v64.0 APEX OS - Clean Patch Installer

echo ========================================================================
echo    VENDETTA v64.0 APEX OS - CLEAN-SLATE PATCH INSTALLER
echo ========================================================================
echo.

set "PY_CMD=python"
python --version >nul 2>&1
if errorlevel 1 set "PY_CMD=py -3"

set "PATCH_FILE=%~1"
if not "%PATCH_FILE%"=="" goto :HAVE_PATCH

echo [INFO] Choose the patch_*.zip file to install...
for /f "usebackq delims=" %%F in (`powershell -NoProfile -Command "Add-Type -AssemblyName System.Windows.Forms; $d = New-Object System.Windows.Forms.OpenFileDialog; $d.Filter = 'VenDetta Patch (*.zip)|*.zip'; $d.Title = 'Select VenDetta Patch ZIP'; if ($d.ShowDialog() -eq 'OK') { $d.FileName }"`) do set "PATCH_FILE=%%F"

if not "%PATCH_FILE%"=="" goto :HAVE_PATCH
echo [CANCELLED] No patch file selected.
pause
exit /b 0

:HAVE_PATCH
echo [1/4] Closing running VenDetta processes...
taskkill /F /IM VenDetta.exe >nul 2>&1
taskkill /F /IM SovereignEngine.exe >nul 2>&1

echo [2/4] Applying patch: %PATCH_FILE%
%PY_CMD% -c "import sys; from pathlib import Path; from sovereign_updater import IncrementalOTAUpdater; u = IncrementalOTAUpdater(Path('.')); r = u.apply_local_patch_zip(Path(sys.argv[1]), progress_cb=lambda p, m: print(f'  [{p:3d}%%] {m}')); print('RESULT:', r.get('message')); sys.exit(0 if r.get('ok') else 1)" "%PATCH_FILE%"
if errorlevel 1 goto :PATCH_FAIL

echo [3/4] Auto-Cleaning ALL old caches, bytecode, build files and stale settings...
if exist sovereign_cleaner.py %PY_CMD% sovereign_cleaner.py --force --version=64.0.0

echo.
echo [4/4] Clean patch installed! Rebuilding VenDetta.exe and launching...
call "%~dp0START_VENDETTA.bat" --rebuild
exit /b 0

:PATCH_FAIL
echo [ERROR] Patch failed! Your previous files were restored automatically.
pause
exit /b 1
