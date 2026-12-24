@echo off
rem Offline check of the cutscene focus: the built TruDoF.asi over the exe's own code (nothing of the exe is written on
rem disk). A sanity variant whose camera looks the other way must FAIL.
rem Usage: extras\dof\test\cine_check.cmd C:\path\to\tru.exe    (exit 0 = PASS; writes only under build\)
setlocal
if "%~1"=="" (
    echo Usage: cine_check.cmd ^<tru.exe^>
    exit /b 2
)
set "ROOT=%~dp0..\..\.."
set "OUT=%ROOT%\build\extras\dof\test"
if not exist "%OUT%" mkdir "%OUT%"
call "%ROOT%\extras\build_plugin.cmd" dof TruDoF
if errorlevel 1 exit /b %errorlevel%
copy /y "%ROOT%\build\extras\dof\TruDoF.asi" "%OUT%\TruDoF.asi" >nul
(echo [DoF]& echo Enabled=0& echo Cinematic=1) > "%OUT%\TruDoF.ini"
call "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat" amd64_x86 >nul
if errorlevel 1 exit /b %errorlevel%
set "CL_ARGS=/nologo /O1 /W4 /WX /EHsc /std:c++17 /D_CRT_SECURE_NO_WARNINGS"
set "LINK_ARGS=/link /BASE:0x30000000 /DYNAMICBASE:NO /FIXED"
cl %CL_ARGS% /Fo"%OUT%\cine_check.obj" /Fe"%OUT%\cine_check.exe" "%~dp0cine_check.cpp" %LINK_ARGS%
if errorlevel 1 exit /b %errorlevel%
cl %CL_ARGS% /DBREAK_CINE /Fo"%OUT%\cine_check_broken.obj" /Fe"%OUT%\cine_check_broken.exe" "%~dp0cine_check.cpp" %LINK_ARGS% >nul
if errorlevel 1 exit /b %errorlevel%
"%OUT%\cine_check.exe" "%~1" "%OUT%\TruDoF.asi"
set "RC=%errorlevel%"
echo --- sanity: a camera that looks the other way must fail
"%OUT%\cine_check_broken.exe" "%~1" "%OUT%\TruDoF.asi" >nul
set "RB=%errorlevel%"
if not "%RC%"=="0" exit /b %RC%
if "%RB%"=="0" (
    echo FAIL: the broken variant passed - the harness does not see the camera
    exit /b 1
)
echo sanity PASS: the broken variant fails
