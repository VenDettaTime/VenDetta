@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Sovereign Radar v15.5 MIRROR — 1-Click Incremental Patch Publisher
python "%~dp0publish_update.py"
pause
