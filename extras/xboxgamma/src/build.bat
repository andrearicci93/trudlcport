@echo off
rem Builds TruXboxGamma.asi (32-bit x86 DLL) with the MSVC Build Tools.
rem Usage: run from this folder (extras\xboxgamma\src). Adjust VCVARS if your Visual Studio is elsewhere.
setlocal
set "SRC=%~dp0"
set "VCVARS=%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat"
if not exist "%VCVARS%" (
    echo Visual Studio 2022 Build Tools not found: "%VCVARS%"
    exit /b 1
)
call "%VCVARS%" amd64_x86 >nul || exit /b 1
cl /nologo /LD /O2 /MT /W4 /WX /std:c++17 /D_CRT_SECURE_NO_WARNINGS /Fo"%SRC%TruXboxGamma.obj" /Fe"%SRC%TruXboxGamma.asi" "%SRC%TruXboxGamma.cpp" /link /NOLOGO kernel32.lib user32.lib gdi32.lib || exit /b 1
del "%SRC%TruXboxGamma.obj" "%SRC%TruXboxGamma.exp" "%SRC%TruXboxGamma.lib" 2>nul
echo built %SRC%TruXboxGamma.asi
