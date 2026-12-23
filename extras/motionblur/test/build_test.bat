@echo off
rem Builds the offline harness mb_offline_test.exe (x86) into build\extras\motionblur\test. Usage, after src\build.bat:
rem   mb_offline_test install <tru.exe> build\extras\motionblur\TruMotionBlur.asi [core^|guard]
rem   mb_offline_test engine <tru.exe>
rem   mb_offline_test d3d
setlocal
set "SRC=%~dp0"
for %%I in ("%~dp0..\..\..") do set "ROOT=%%~fI"
set "OUT=%ROOT%\build\extras\motionblur\test"
set VCVARS="C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat"
call %VCVARS% amd64_x86 >nul || exit /b 1
if not exist "%OUT%" mkdir "%OUT%"
rem the image base keeps 0x400000 free for the mapped game exe
cl /nologo /O2 /MT /W4 /WX /std:c++17 /D_CRT_SECURE_NO_WARNINGS /Fo"%OUT%\\" /Fe"%OUT%\mb_offline_test.exe" "%SRC%mb_offline_test.cpp" "%SRC%mb_engine_test.cpp" /link /NOLOGO /BASE:0x30000000 /DYNAMICBASE:NO kernel32.lib user32.lib d3d9.lib dxguid.lib || exit /b 1
del "%OUT%\*.obj" 2>nul
echo built %OUT%\mb_offline_test.exe
