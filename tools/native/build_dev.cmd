@echo off
rem Build tools\native\trudev.dll (64-bit, Visual Studio Build Tools): native kernels of the developer tools, never part of
rem the installer. Optional: without it tools\trudev.py uses the bsdiff4 package, for the same bytes.
setlocal
call "%~dp0vcenv.cmd" amd64
if errorlevel 1 exit /b %errorlevel%
cd /d "%~dp0"
if not exist obj mkdir obj
cl /nologo /O2 /std:c11 /LD /MT /W3 /Foobj\ /Fe:trudev.dll trudev.c libsais\libsais.c /link /NOLOGO /IMPLIB:obj\trudev.lib /Brepro
