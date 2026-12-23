@echo off
rem Double-click start on Windows: runs install.ps1, which only finds (or sets up) Python and starts
rem scripts\install_dlc.py (the guided mode without arguments). Arguments are passed on, e.g.
rem   install.bat --game "D:\Steam\steamapps\common\Tomb Raider Underworld" --verify
rem PowerShell 7 (pwsh) when it is there, else Windows PowerShell 5.1; install.ps1 runs in both
where pwsh >nul 2>nul
if errorlevel 1 goto winps
pwsh -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
goto done
:winps
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
:done
set rc=%ERRORLEVEL%
if "%~1"=="" pause
exit /b %rc%
