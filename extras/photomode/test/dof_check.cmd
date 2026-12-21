@echo off
rem Offline check of the photo mode's depth of field: palette maths, and the exe's own effect code run on the values the
rem module fills in (nothing of the exe is written). A sanity variant built with /DBREAK_DOF must FAIL.
rem Usage: extras\photomode\test\dof_check.cmd C:\path\to\tru.exe    (exit 0 = PASS; writes only under build\)
setlocal
if "%~1"=="" (
    echo Usage: dof_check.cmd ^<tru.exe^>
    exit /b 2
)
set "OUT=%~dp0..\..\..\build\extras\photomode\test"
if not exist "%OUT%" mkdir "%OUT%"
call "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat" amd64_x86 >nul
if errorlevel 1 exit /b %errorlevel%
set "CL_ARGS=/nologo /O1 /W4 /WX /EHsc /std:c++17 /D_CRT_SECURE_NO_WARNINGS"
set "LINK_ARGS=/link /BASE:0x30000000 /DYNAMICBASE:NO /FIXED"
cl %CL_ARGS% /Fo"%OUT%\dof_check.obj" /Fe"%OUT%\dof_check.exe" "%~dp0dof_check.cpp" %LINK_ARGS%
if errorlevel 1 exit /b %errorlevel%
cl %CL_ARGS% /DBREAK_DOF /Fo"%OUT%\dof_check_broken.obj" /Fe"%OUT%\dof_check_broken.exe" "%~dp0dof_check.cpp" %LINK_ARGS% >nul
if errorlevel 1 exit /b %errorlevel%
"%OUT%\dof_check.exe" "%~1"
set "RC=%errorlevel%"
echo --- sanity: the effect not switched on must fail
"%OUT%\dof_check_broken.exe" "%~1" >nul
set "RB=%errorlevel%"
if not "%RC%"=="0" exit /b %RC%
if "%RB%"=="0" (
    echo FAIL: the broken variant passed - the harness does not see the module's values
    exit /b 1
)
echo sanity PASS: the broken variant fails
