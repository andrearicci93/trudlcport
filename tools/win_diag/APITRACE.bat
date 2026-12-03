@echo off
rem apitrace capture (D3D9) of tru.exe. Starts the game directly (not from Steam); the trace goes to C:\tru-port\work\apitrace.
rem Use ONLY for short sessions: load the save, go to the spot, look at the defect for a few seconds, then quit the game.
rem The trace contains all loaded textures: it can exceed a few GB.
if not exist "C:\tru-port\work\apitrace" mkdir "C:\tru-port\work\apitrace"
cd /d "C:\Program Files (x86)\Steam\steamapps\common\Tomb Raider Underworld"
"C:\tru-port\tools\apitrace\x\apitrace-14.0-win32\bin\apitrace.exe" trace --api d3d9 --timestamp --output "C:\tru-port\work\apitrace\tru.trace" tru.exe
echo.
echo Capture finished. Files in C:\tru-port\work\apitrace
dir "C:\tru-port\work\apitrace"
pause
