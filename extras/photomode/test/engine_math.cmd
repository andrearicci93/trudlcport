@echo off
rem Offline check of the engine math the photo mode calls (Matrix::Build 0x49dd70, OrthonormalInverse3x4 0x49be10):
rem maps the exe's .text / .rdata / .data at their addresses in a test process and calls the two functions with the
rem plugin's function types. Checks: stack balanced, matrix orthonormal, inverse exact, view = column 2, roll pure.
rem Usage: extras\photomode\test\engine_math.cmd C:\path\to\tru.exe      (exit 0 = PASS; nothing is written)
setlocal
if "%~1"=="" (
    echo Usage: engine_math.cmd ^<tru.exe^>
    exit /b 2
)
set "OUT=%~dp0..\..\..\build\extras\photomode\test"
if not exist "%OUT%" mkdir "%OUT%"
call "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat" amd64_x86 >nul
if errorlevel 1 exit /b %errorlevel%
cl /nologo /O1 /EHsc /Fo"%OUT%\engine_math.obj" /Fe"%OUT%\engine_math.exe" "%~dp0engine_math.cpp" /link /BASE:0x30000000 /DYNAMICBASE:NO /FIXED >nul
if errorlevel 1 exit /b %errorlevel%
"%OUT%\engine_math.exe" "%~1"
