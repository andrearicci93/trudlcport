@echo off
rem Offline check of the photo-mode panel logic (src/TruPhotoMode_ui.h, no engine, no Direct3D): navigation, value
rem limits, hint bar per device, key repeat. A sanity variant built with /DTRU_UI_BREAK_CLAMP (the limits switched
rem off inside the module) must FAIL.
rem Usage: extras\photomode\test\ui_check.cmd      (exit 0 = PASS; writes only under build\extras\photomode\test)
setlocal
set "OUT=%~dp0..\..\..\build\extras\photomode\test"
if not exist "%OUT%" mkdir "%OUT%"
call "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat" amd64_x86 >nul
if errorlevel 1 exit /b %errorlevel%
set "CL_ARGS=/nologo /O1 /W4 /WX /EHsc /std:c++17 /D_CRT_SECURE_NO_WARNINGS"
cl %CL_ARGS% /Fo"%OUT%\ui_check.obj" /Fe"%OUT%\ui_check.exe" "%~dp0ui_check.cpp" >nul
if errorlevel 1 exit /b %errorlevel%
cl %CL_ARGS% /DTRU_UI_BREAK_CLAMP /Fo"%OUT%\ui_check_broken.obj" /Fe"%OUT%\ui_check_broken.exe" "%~dp0ui_check.cpp" >nul
if errorlevel 1 exit /b %errorlevel%
"%OUT%\ui_check.exe"
set "RC=%errorlevel%"
echo --- sanity: the module without its limits must fail
"%OUT%\ui_check_broken.exe" > "%OUT%\ui_check_broken.txt"
set "RB=%errorlevel%"
findstr /b FAIL "%OUT%\ui_check_broken.txt"
if not "%RC%"=="0" exit /b %RC%
if "%RB%"=="0" (
    echo FAIL: the broken variant passed - the harness does not see the limits
    exit /b 1
)
echo sanity PASS: the broken variant fails
