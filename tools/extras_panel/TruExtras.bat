@echo off
rem Opens the extras panel (needs only the PowerShell that ships with Windows).
powershell -NoProfile -ExecutionPolicy Bypass -STA -WindowStyle Hidden -File "%~dp0TruExtras.ps1" %*
