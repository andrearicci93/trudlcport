@echo off
rem Offline check of the engine calls TruPhotoMode 0.2.2 adds (EulerOf 0x5e1cb0, Query 0x493330), with the camera
rem builder 0x5eda10 as the reference: maps the exe's .text / .rdata / .data at their addresses in a test process.
rem Usage: engine_camera.cmd C:\path\to\tru.exe      (exit 0 = PASS; nothing is written next to the exe)
setlocal
if "%~1"=="" (
    echo Usage: engine_camera.cmd ^<tru.exe^>
    exit /b 2
)
set "OUT=%~dp0out"
if not exist "%OUT%" mkdir "%OUT%"
call "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat" amd64_x86 >nul
if errorlevel 1 exit /b %errorlevel%
cl /nologo /O1 /EHsc /Fo"%OUT%\engine_camera.obj" /Fe"%OUT%\engine_camera.exe" "%~dp0engine_camera.cpp" /link /BASE:0x30000000 /DYNAMICBASE:NO /FIXED >nul
if errorlevel 1 exit /b %errorlevel%
"%OUT%\engine_camera.exe" "%~1"
