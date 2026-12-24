@echo off
rem Build an extra's ASI plugin with the Visual Studio Build Tools (x86).
rem Usage: call extras\build_plugin.cmd <extra id> <plugin name>     e.g.  call extras\build_plugin.cmd unlockall TruUnlockAll
rem Output: build\extras\<extra id>\<plugin name>.asi and .ini (build\ is not tracked).
setlocal

if "%~2"=="" (
    echo Usage: call extras\build_plugin.cmd ^<extra id^> ^<plugin name^>
    exit /b 2
)
set "ID=%~1"
set "NAME=%~2"
set "SRC=%~dp0%ID%\src"
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "OUT=%ROOT%\build\extras\%ID%"

if not exist "%SRC%\%NAME%.cpp" (
    echo Plugin source not found: "%SRC%\%NAME%.cpp"
    exit /b 2
)
if not exist "%OUT%" mkdir "%OUT%"

call "%ROOT%\tools\native\vcenv.cmd" amd64_x86
if errorlevel 1 exit /b %errorlevel%

cl /nologo /LD /O2 /MT /W4 /WX /EHsc /std:c++17 /D_CRT_SECURE_NO_WARNINGS /Fo"%OUT%\%NAME%.obj" /Fe"%OUT%\%NAME%.asi" "%SRC%\%NAME%.cpp" /link /NOLOGO kernel32.lib
if errorlevel 1 exit /b %errorlevel%
copy /y "%SRC%\%NAME%.ini" "%OUT%\%NAME%.ini" >nul
