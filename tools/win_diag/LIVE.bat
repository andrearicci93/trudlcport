@echo off
rem Automatic LIVE recording for the TRU DLC port: double-click, then start/play. Nothing to press.
rem Writes to C:\tru-port\work\live\<date_time>. Stops by itself 20 s after the game closes.
title TRU LIVE - keep this window open while you play
set PS=%SystemRoot%\SysWOW64\WindowsPowerShell\v1.0\powershell.exe
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmm"') do set STAMP=%%i
set OUT=C:\tru-port\work\live\%STAMP%
mkdir "%OUT%" 2>nul
echo Recording to: %OUT%
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0trudlcport_diag.ps1" -Mode Live -Out "%OUT%" -DumpMode Full -NoPrompt
echo.
echo DONE. Data in %OUT%  - tell Claude.
pause
