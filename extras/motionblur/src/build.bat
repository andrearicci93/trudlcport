@echo off
rem Builds TruMotionBlur.asi (32-bit DLL) with the MSVC Build Tools (x86 target) into build\extras\motionblur.
rem Usage: run from anywhere. Adjust VCVARS if your Visual Studio is elsewhere.
rem TruMotionBlurShaders.h is generated: python -I tools/motion_blur_shaders.py header extras/motionblur/src/TruMotionBlurShaders.h
setlocal
set "SRC=%~dp0"
for %%I in ("%~dp0..\..\..") do set "ROOT=%%~fI"
set "OUT=%ROOT%\build\extras\motionblur"
set VCVARS="C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat"
call %VCVARS% amd64_x86 >nul || exit /b 1
if not exist "%OUT%" mkdir "%OUT%"
cl /nologo /LD /O2 /MT /W4 /WX /std:c++17 /D_CRT_SECURE_NO_WARNINGS /Fo"%OUT%\TruMotionBlur.obj" /Fe"%OUT%\TruMotionBlur.asi" "%SRC%TruMotionBlur.cpp" /link /NOLOGO kernel32.lib dxguid.lib || exit /b 1
copy /y "%SRC%TruMotionBlur.ini" "%OUT%\TruMotionBlur.ini" >nul
del "%OUT%\TruMotionBlur.obj" "%OUT%\TruMotionBlur.exp" "%OUT%\TruMotionBlur.lib" 2>nul
echo built %OUT%\TruMotionBlur.asi
