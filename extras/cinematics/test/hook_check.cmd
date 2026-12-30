@echo off
rem Offline harness for TruCinematics.asi: the built ASI is loaded over a mapped tru.exe image (no exe code runs).
rem Checks Enabled=1 installs fourteen guarded jmp detours, Enabled=0 writes nothing, and a changed guard byte (hook or
rem data site) makes the plugin refuse everything.
rem Usage: extras\cinematics\test\hook_check.cmd C:\path\to\tru.exe    (exit 0 = PASS; writes only under build\)
setlocal
if "%~1"=="" (
    echo Usage: hook_check.cmd ^<tru.exe^>
    exit /b 2
)
set "ROOT=%~dp0..\..\.."
set "OUT=%ROOT%\build\extras\cinematics\test"
if not exist "%OUT%" mkdir "%OUT%"
call "%ROOT%\extras\build_plugin.cmd" cinematics TruCinematics
if errorlevel 1 exit /b %errorlevel%
copy /y "%ROOT%\build\extras\cinematics\TruCinematics.asi" "%OUT%\TruCinematics.asi" >nul
call "%ROOT%\tools\native\vcenv.cmd" amd64_x86
if errorlevel 1 exit /b %errorlevel%
cl /nologo /O1 /W4 /WX /D_CRT_SECURE_NO_WARNINGS /Fo"%OUT%\hook_check.obj" /Fe"%OUT%\hook_check.exe" "%~dp0hook_check.c" /link /NOLOGO /BASE:0x30000000 /DYNAMICBASE:NO /FIXED kernel32.lib psapi.lib
if errorlevel 1 exit /b %errorlevel%
"%OUT%\hook_check.exe" "%~1" "%OUT%\TruCinematics.asi"
set "RC=%errorlevel%"
echo --- negative control: a changed guard byte must refuse
if not "%RC%"=="0" exit /b %RC%
echo PASS: hooks install and guard/disable paths write nothing
exit /b 0
