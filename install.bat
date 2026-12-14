@echo off
rem Double-click start on Windows: runs install.ps1, which only finds (or sets up) Python and starts
rem scripts\install_dlc.py (the guided mode without arguments). Arguments are passed on, e.g.
rem   install.bat --game "D:\Steam\steamapps\common\Tomb Raider Underworld" --verify
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
set rc=%ERRORLEVEL%
if "%~1"=="" pause
exit /b %rc%
