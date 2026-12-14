@echo off
rem Builds TruMotionBlur.asi (32-bit DLL) with the MSVC Build Tools (x86 target).
rem Usage: run from this folder. Adjust VCVARS if your Visual Studio is elsewhere.
set VCVARS="C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat"
call %VCVARS% amd64_x86 >nul || exit /b 1
cl /nologo /LD /O2 /MT /W4 TruMotionBlur.cpp /link /OUT:TruMotionBlur.asi kernel32.lib || exit /b 1
del TruMotionBlur.obj TruMotionBlur.exp TruMotionBlur.lib 2>nul
echo built TruMotionBlur.asi
