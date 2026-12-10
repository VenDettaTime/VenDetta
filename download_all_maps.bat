@echo off
chcp 65001 >nul
cd /d "%~dp0"
title VenDetta v24.1 — Full Albion Maps and Icons Downloader
echo ====================================================================
echo   VenDetta v24.1 - Downloading ALL Real Maps + Items + Spells Icons
echo ====================================================================
python "%~dp0download_all_maps.py"
