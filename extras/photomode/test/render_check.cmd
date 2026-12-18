@echo off
rem Offline check of the photo-mode UI drawing through the plugin's present hook on a real Direct3D 9 device (hidden
rem window, 1920x1080 back buffer): panel and hint band in the game's band colour, selected row, text, pad glyphs,
rem device state put back, screenshot taken before the UI is drawn (render_check.py compares the PNG with the scene),
rem nothing drawn when hidden / left / not presented, font texture released. A sanity variant built with
rem /DTRU_UI_BREAK_RESTORE (the overlay does not put the device state back) must FAIL.
rem Usage: extras\photomode\test\render_check.cmd   (exit 0 = PASS; writes only under build\extras\photomode\test)
setlocal
set "OUT=%~dp0..\..\..\build\extras\photomode\test"
set "PNG=%OUT%\render_check"
if not exist "%OUT%" mkdir "%OUT%"
if exist "%PNG%" rmdir /s /q "%PNG%"
if exist "%PNG%_broken" rmdir /s /q "%PNG%_broken"
call "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat" amd64_x86 >nul
if errorlevel 1 exit /b %errorlevel%
set "CL_ARGS=/nologo /O1 /W4 /WX /EHsc /std:c++17 /D_CRT_SECURE_NO_WARNINGS"
set "LINK_ARGS=/link /SUBSYSTEM:CONSOLE /BASE:0x400000 /DYNAMICBASE:NO /FIXED"
cl %CL_ARGS% /Fo"%OUT%\render_check.obj" /Fe"%OUT%\render_check.exe" "%~dp0render_check.cpp" %LINK_ARGS% >nul
if errorlevel 1 exit /b %errorlevel%
cl %CL_ARGS% /DTRU_UI_BREAK_RESTORE /Fo"%OUT%\render_check_broken.obj" /Fe"%OUT%\render_check_broken.exe" "%~dp0render_check.cpp" %LINK_ARGS% >nul
if errorlevel 1 exit /b %errorlevel%
pushd "%OUT%"
"%OUT%\render_check.exe" "%PNG%"
set "RC=%errorlevel%"
popd
if not "%RC%"=="0" exit /b %RC%
python -I "%~dp0render_check.py" "%PNG%"
if errorlevel 1 exit /b 1
echo --- sanity: an overlay that does not put the device state back must fail
pushd "%OUT%"
"%OUT%\render_check_broken.exe" "%PNG%_broken" > "%OUT%\render_check_broken.txt"
set "RB=%errorlevel%"
popd
findstr /b FAIL "%OUT%\render_check_broken.txt"
if "%RB%"=="0" (
    echo FAIL: the broken variant passed - the harness does not see the device state
    exit /b 1
)
echo sanity PASS: the broken variant fails
