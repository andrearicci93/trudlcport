@echo off
rem The compiler environment of the Visual Studio Build Tools, kept in a file: vcvarsall.bat starts a dozen of processes and
rem takes several seconds for each build, for the same answer every time.
rem Usage: call tools\native\vcenv.cmd <amd64 | amd64_x86>     sets INCLUDE, LIB, LIBPATH and puts cl, link and rc on the PATH
rem Kept in %LOCALAPPDATA%\tru-gates\vcenv_<arch>.cmd; made again when vcvarsall.bat or the default tool set changes, or
rem when the kept compiler is gone. Delete the file to make it again by hand.
set "VC_ROOT=%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build"
if not exist "%VC_ROOT%\vcvarsall.bat" ( echo Visual Studio Build Tools vcvarsall.bat not found: "%VC_ROOT%\vcvarsall.bat" & exit /b 2 )
set "VC_KEPT=%LOCALAPPDATA%\tru-gates\vcenv_%~1.cmd"
set "VC_VER="
if exist "%VC_ROOT%\Microsoft.VCToolsVersion.default.txt" set /p VC_VER=<"%VC_ROOT%\Microsoft.VCToolsVersion.default.txt"
for %%I in ("%VC_ROOT%\vcvarsall.bat") do set "VC_STAMP=%%~tI %%~zI %VC_VER%"
set "VC_WAS="
set "VC_CL="
if exist "%VC_KEPT%" call "%VC_KEPT%"
if "%VC_WAS%"=="%VC_STAMP%" if exist "%VC_CL%" exit /b 0

setlocal
call "%VC_ROOT%\vcvarsall.bat" %1 >nul
if errorlevel 1 exit /b %errorlevel%
set "CLP="
set "RCP="
for %%X in (cl.exe) do set "CLP=%%~$PATH:X"
for %%X in (rc.exe) do set "RCP=%%~$PATH:X"
if not defined CLP ( echo cl.exe is not on the PATH after vcvarsall.bat %1 & exit /b 2 )
for %%I in ("%CLP%") do set "CLD=%%~dpI"
for %%I in ("%RCP%") do set "RCD=%%~dpI"
if not exist "%LOCALAPPDATA%\tru-gates" mkdir "%LOCALAPPDATA%\tru-gates"
rem the cross compiler takes mspdb and other libraries from the folder of the native one
> "%VC_KEPT%.tmp" (
    echo set "VC_WAS=%VC_STAMP%"
    echo set "VC_CL=%CLP%"
    echo set "INCLUDE=%INCLUDE%"
    echo set "LIB=%LIB%"
    echo set "LIBPATH=%LIBPATH%"
    echo set "PATH=%CLD%;%VCToolsInstallDir%bin\Hostx64\x64;%RCD%;%%PATH%%"
)
move /y "%VC_KEPT%.tmp" "%VC_KEPT%" >nul
endlocal
call "%VC_KEPT%"
exit /b 0
