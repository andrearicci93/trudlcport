@echo off
rem Offline check of the screenshot path after the back buffer copy (format conversion, box filter, PNG writer): builds
rem capture_png.cpp with the plugin source compiled in, writes three PNG files from a synthetic frame into a fresh
rem folder under build\, then capture_png.py decodes them and compares them with the pattern (and runs its selftest).
rem Usage: extras\photomode\test\capture_png.cmd      (exit 0 = PASS; writes only under build\extras\photomode\test)
setlocal
set "OUT=%~dp0..\..\..\build\extras\photomode\test"
set "SHOTS=%OUT%\capture_png"
if not exist "%OUT%" mkdir "%OUT%"
if exist "%SHOTS%" rmdir /s /q "%SHOTS%"
call "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat" amd64_x86 >nul
if errorlevel 1 exit /b %errorlevel%
cl /nologo /O1 /W4 /WX /EHsc /std:c++17 /D_CRT_SECURE_NO_WARNINGS /Fo"%OUT%\capture_png.obj" /Fe"%OUT%\capture_png.exe" "%~dp0capture_png.cpp" /link /SUBSYSTEM:CONSOLE >nul
if errorlevel 1 exit /b %errorlevel%
pushd "%OUT%"
"%OUT%\capture_png.exe" "%SHOTS%"
set "RC=%errorlevel%"
popd
if not "%RC%"=="0" exit /b %RC%
python -I "%~dp0capture_png.py" "%SHOTS%"
if errorlevel 1 exit /b 1
python -I "%~dp0capture_png.py" "%SHOTS%" --selftest
