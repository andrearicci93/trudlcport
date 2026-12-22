@echo off
rem TRU DLC port - Windows installer front end (proposal): opens the installer window (Show-TruConverter.ps1).
rem Nothing is changed before you confirm it in the window. The same in a terminal, with every option:
rem   powershell -NoProfile -ExecutionPolicy Bypass -File Invoke-TruConverter.ps1 -?
rem Arguments of this file go to the window, e.g.  Start-Installer.bat -Language de -Theme dark
setlocal
set "PS=%windir%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%PS%" set "PS=powershell.exe"
"%PS%" -NoProfile -STA -ExecutionPolicy Bypass -File "%~dp0Show-TruConverter.ps1" %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" pause
endlocal & exit /b %RC%
