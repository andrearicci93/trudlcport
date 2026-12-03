@echo off
rem Windows wrapper for credits_convert.py
rem Usage:  credits_convert.bat "<DLC1 Xbox content folder>" [options]
rem Useful options: -o <folder> --game-dir "<game folder>" --rad "<...\radvideo64.exe>" --ffmpeg "<...\ffmpeg.exe>"
setlocal
set "HERE=%~dp0"
where py >nul 2>nul && ( py -3 "%HERE%credits_convert.py" %* & goto :end )
where python >nul 2>nul && ( python "%HERE%credits_convert.py" %* & goto :end )
echo ERROR: Python 3 not found. Install it from https://www.python.org/downloads/
exit /b 1
:end
exit /b %ERRORLEVEL%
