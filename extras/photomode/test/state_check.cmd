@echo off
rem Offline check of how the photo mode gives the game state back (fault path, pause menu, cinematic, time scale,
rem refused entries, hide-UI byte, button prompts, HUD draw): builds state_check.cpp with the plugin source compiled in and runs it. The engine
rem globals lie in zeroed memory of the test image, linked at 0x400000 (the exe is not needed). A sanity variant built with
rem /DBREAK_LEAVE (the plugin's freeze is not marked as its own, so Leave keeps the bit) must FAIL.
rem Usage: extras\photomode\test\state_check.cmd      (exit 0 = PASS; writes only under build\extras\photomode\test)
setlocal
set "OUT=%~dp0..\..\..\build\extras\photomode\test"
if not exist "%OUT%" mkdir "%OUT%"
call "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat" amd64_x86 >nul
if errorlevel 1 exit /b %errorlevel%
set "CL_ARGS=/nologo /O1 /W4 /WX /EHsc /std:c++17 /D_CRT_SECURE_NO_WARNINGS"
set "LINK_ARGS=/link /SUBSYSTEM:CONSOLE /BASE:0x400000 /DYNAMICBASE:NO /FIXED"
cl %CL_ARGS% /Fo"%OUT%\state_check.obj" /Fe"%OUT%\state_check.exe" "%~dp0state_check.cpp" %LINK_ARGS% >nul
if errorlevel 1 exit /b %errorlevel%
cl %CL_ARGS% /DBREAK_LEAVE /Fo"%OUT%\state_check_broken.obj" /Fe"%OUT%\state_check_broken.exe" "%~dp0state_check.cpp" %LINK_ARGS% >nul
if errorlevel 1 exit /b %errorlevel%
pushd "%OUT%"
"%OUT%\state_check.exe"
set "RC=%errorlevel%"
echo --- sanity: Leave without the freeze-bit restore must fail
"%OUT%\state_check_broken.exe" >nul
set "RB=%errorlevel%"
popd
if not "%RC%"=="0" exit /b %RC%
if "%RB%"=="0" (
    echo FAIL: the broken variant passed - the harness does not see the restore
    exit /b 1
)
echo sanity PASS: the broken variant fails
