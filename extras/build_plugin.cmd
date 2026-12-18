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
set "VCVARS=%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat"

if not exist "%SRC%\%NAME%.cpp" (
    echo Plugin source not found: "%SRC%\%NAME%.cpp"
    exit /b 2
)
if not exist "%VCVARS%" (
    echo Visual Studio Build Tools vcvarsall.bat not found: "%VCVARS%"
    exit /b 2
)
if not exist "%OUT%" mkdir "%OUT%"

call "%VCVARS%" amd64_x86 >nul
if errorlevel 1 exit /b %errorlevel%

cl /nologo /LD /O2 /MT /W4 /WX /EHsc /std:c++17 /D_CRT_SECURE_NO_WARNINGS /Fo"%OUT%\%NAME%.obj" /Fe"%OUT%\%NAME%.asi" "%SRC%\%NAME%.cpp" /link /NOLOGO kernel32.lib
if errorlevel 1 exit /b %errorlevel%
copy /y "%SRC%\%NAME%.ini" "%OUT%\%NAME%.ini" >nul
