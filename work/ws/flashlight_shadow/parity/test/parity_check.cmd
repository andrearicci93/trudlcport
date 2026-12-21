@echo off
rem Offline check of the flashlight site: the exe's own code with the stock bytes and with both patches. A sanity
rem variant that reads the wrong level byte (/DBREAK_PARITY) must FAIL.
rem Usage: parity_check.cmd C:\path\to\tru.exe    (exit 0 = PASS; writes only under build\)
setlocal
if "%~1"=="" (
    echo Usage: parity_check.cmd ^<tru.exe^>
    exit /b 2
)
set "OUT=%~dp0..\..\..\..\..\build\flash_parity\test"
if not exist "%OUT%" mkdir "%OUT%"
call "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat" amd64_x86 >nul
if errorlevel 1 exit /b %errorlevel%
set "CL_ARGS=/nologo /O1 /W4 /WX /EHsc /std:c++17 /D_CRT_SECURE_NO_WARNINGS"
set "LINK_ARGS=/link /BASE:0x30000000 /DYNAMICBASE:NO /FIXED"
cl %CL_ARGS% /Fo"%OUT%\parity_check.obj" /Fe"%OUT%\parity_check.exe" "%~dp0parity_check.cpp" %LINK_ARGS%
if errorlevel 1 exit /b %errorlevel%
cl %CL_ARGS% /DBREAK_PARITY /Fo"%OUT%\parity_broken.obj" /Fe"%OUT%\parity_broken.exe" "%~dp0parity_check.cpp" %LINK_ARGS% >nul
if errorlevel 1 exit /b %errorlevel%
"%OUT%\parity_check.exe" "%~1"
set "RC=%errorlevel%"
"%OUT%\parity_broken.exe" "%~1" >nul
set "RB=%errorlevel%"
if not "%RC%"=="0" exit /b %RC%
if "%RB%"=="0" (
    echo FAIL: the broken variant passed - the harness does not see the level byte
    exit /b 1
)
echo sanity PASS: the broken variant fails
