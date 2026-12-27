@echo off
rem Build tools\native\trufast.dll (64-bit) with the newest Visual Studio, any edition or the Build Tools, that has the
rem C++ tools. The library is optional: without it the Python / numpy code gives the same bytes, slower.
setlocal
set "VS="
set "PATH=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer;%PATH%"
for /f "usebackq delims=" %%i in (`vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VS=%%i"
if not defined VS ( echo No Visual Studio with the C++ tools found & exit /b 2 )
call "%VS%\VC\Auxiliary\Build\vcvarsall.bat" amd64 >nul 2>nul
cd /d "%~dp0"
if not exist obj mkdir obj
set "LD=libdeflate\lib"
cl /nologo /O2 /std:c11 /LD /MT /W3 /Foobj\ /Fe:trufast.dll trufast.c %LD%\adler32.c %LD%\deflate_compress.c %LD%\deflate_decompress.c %LD%\utils.c %LD%\zlib_compress.c %LD%\zlib_decompress.c %LD%\x86\cpu_features.c /link /NOLOGO /IMPLIB:obj\trufast.lib /Brepro
