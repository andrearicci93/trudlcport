@echo off
rem Build tools\native\trufast.dll (64-bit, Visual Studio Build Tools). The library is optional: without it the
rem Python / numpy code gives the same bytes, slower.
setlocal
set "VCVARS=%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat"
if not exist "%VCVARS%" ( echo Visual Studio Build Tools not found: "%VCVARS%" & exit /b 2 )
call "%VCVARS%" amd64 >nul 2>nul
cd /d "%~dp0"
if not exist obj mkdir obj
set "LD=libdeflate\lib"
cl /nologo /O2 /std:c11 /LD /MT /W3 /Foobj\ /Fe:trufast.dll trufast.c %LD%\adler32.c %LD%\deflate_compress.c %LD%\deflate_decompress.c %LD%\utils.c %LD%\zlib_compress.c %LD%\zlib_decompress.c %LD%\x86\cpu_features.c /link /NOLOGO /IMPLIB:obj\trufast.lib /Brepro
