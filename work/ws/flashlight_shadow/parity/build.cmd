@echo off
rem Build TruFlashParity.asi (Visual Studio Build Tools, x86) into build\flash_parity\ (not tracked).
setlocal
set "OUT=%~dp0..\..\..\..\build\flash_parity"
if not exist "%OUT%" mkdir "%OUT%"
call "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat" amd64_x86 >nul
if errorlevel 1 exit /b %errorlevel%
cl /nologo /LD /O2 /MT /W4 /WX /EHsc /std:c++17 /Fo"%OUT%\TruFlashParity.obj" /Fe"%OUT%\TruFlashParity.asi" "%~dp0src\TruFlashParity.cpp" /link /NOLOGO kernel32.lib
if errorlevel 1 exit /b %errorlevel%
copy /y "%~dp0src\TruFlashParity.ini" "%OUT%\TruFlashParity.ini" >nul
