@echo off
rem TRU DLC port - Windows diagnostics. Starts 32-bit PowerShell (like the game). Changes nothing without saying so.
rem (no blocks inside parentheses: paths such as "Program Files (x86)" would break them)
setlocal
cd /d "%~dp0"
set "PS=%windir%\SysWOW64\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%PS%" set "PS=powershell.exe"
set "GAMEARG="
set "G="
set "DEFGAME=C:\Program Files (x86)\Steam\steamapps\common\Tomb Raider Underworld"
:menu
cls
echo ==================================================================
echo   TRU DLC port - Windows diagnostics
echo ==================================================================
echo   1) FULL CHECK       (game closed): offline + native Direct3D 9 test
echo                       in a single zip
echo   2) LIVE CHECK       (game running): real fps, vein, screenshots, dumps
echo   3) FIX exe: Steamless + port patch, fully automatic [game closed]
echo   4) A/B test of the graphics backend (dgVoodoo as in the VM / native)
echo   5) Windows automatic crash dumps (administrator)
echo   6) Quick offline check only (no native test)
echo   7) Rebuild the results zip
echo   8) Shader FIX for native D3D9 (cmp with 2 constants) [game closed]
echo   9) Undo the shader FIX (restores the original .drm files)
echo   0) Exit
echo.
echo   Results: trudlcport_diag_result.zip (in this folder)
echo.
set "C="
set /p "C=Choice: "
if "%C%"=="1" goto full
if "%C%"=="2" goto live
if "%C%"=="3" goto fix
if "%C%"=="4" goto backend
if "%C%"=="5" goto crash
if "%C%"=="6" goto offline
if "%C%"=="7" goto zip
if "%C%"=="8" goto fixps
if "%C%"=="9" goto fixps_undo
if "%C%"=="0" goto end
goto menu

:askgame
if defined GAMEARG exit /b 0
if exist "%DEFGAME%\tru.exe" set "G=%DEFGAME%"
if exist "%DEFGAME%\tru.exe" goto askgame_set
set "G="
set /p "G=Game folder (Enter = auto-detect): "
if not defined G exit /b 0
set "G=%G:"=%"
:askgame_set
if "%G:~-1%"=="\" set "G=%G:~0,-1%"
set GAMEARG=-Game "%G%"
echo Game folder: %G%
exit /b 0

:offline
call :askgame
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0trudlcport_diag.ps1" -Mode Offline %GAMEARG%
echo.
pause
goto menu

:full
call :askgame
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0trudlcport_diag.ps1" -Mode Offline %GAMEARG%
echo.
echo ---- Native Direct3D 9 test ----
if exist "%~dp0native_test\trudlcport_native_result.zip" del /q "%~dp0native_test\trudlcport_native_result.zip"
if exist "%~dp0native_test\SUMMARY.txt" del /q "%~dp0native_test\SUMMARY.txt"
if not defined G goto full_nog
call "%~dp0native_test\RUN_TEST.bat" "%G%"
goto full_done
:full_nog
call "%~dp0native_test\RUN_TEST.bat"
:full_done
if not exist "%~dp0trudlcport_diag_out" mkdir "%~dp0trudlcport_diag_out"
if exist "%~dp0native_test\SUMMARY.txt" copy /y "%~dp0native_test\SUMMARY.txt" "%~dp0trudlcport_diag_out\NATIVE_SUMMARY.txt" >nul
if exist "%~dp0native_test\trudlcport_native_result.zip" copy /y "%~dp0native_test\trudlcport_native_result.zip" "%~dp0trudlcport_diag_out\" >nul
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0trudlcport_diag.ps1" -Mode Zip
echo.
pause
goto menu

:live
call :askgame
echo.
echo  Leave this window open, then start the game from Steam.
echo  F6  = marker (press it when you try the wall-run or see the beige trousers; in full screen also press F12)
echo  F7  = marker + screenshot + dump (use it ONCE on the defect)
echo.
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0trudlcport_diag.ps1" -Mode Live %GAMEARG%
echo.
pause
goto menu

:fix
call :askgame
echo.
echo  FULL exe FIX: if needed, rebuilds the unpacked exe with Steamless (--realign),
echo  applies the port patch, saves the backup and updates the install record.
echo  If needed, it asks for administrator rights. Close the game before continuing.
echo  Can be undone with:  python fix_exe.py --restore
set "OK="
set /p "OK=Proceed? (y = yes, n = no): "
if /i "%OK%"=="y" goto :proceed_ok
if /i not "%OK%"=="s" goto menu
:proceed_ok
set "PY="
where py >nul 2>nul && set "PY=py -3"
if defined PY goto fix_run
where python >nul 2>nul && set "PY=python"
if defined PY goto fix_run
echo Python 3 not found: install it (python.org, with "Add to PATH") and try again.
pause
goto menu
:fix_run
if defined G goto fix_g
%PY% "%~dp0fix_exe.py"
goto fix_end
:fix_g
%PY% "%~dp0fix_exe.py" --game "%G%"
:fix_end
echo.
echo ---- Final check (quick offline) ----
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0trudlcport_diag.ps1" -Mode Offline -SkipDxdiag %GAMEARG%
echo.
pause
goto menu

:backend
call :askgame
echo.
echo   a) dgVoodoo2 as in the VM (unlimited FPS)
echo   b) dgVoodoo2 as in the VM, FPS capped at 60
echo   c) Windows native Direct3D 9 (removes d3d9.dll from the game folder)
echo   r) RESTORE as it was before
echo   x) cancel
set "B="
set /p "B=Choice: "
set "ACT="
if /i "%B%"=="a" set "ACT=dgvoodoo"
if /i "%B%"=="b" set "ACT=dgvoodoo60"
if /i "%B%"=="c" set "ACT=native"
if /i "%B%"=="r" set "ACT=restore"
if not defined ACT goto backend_end
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0trudlcport_diag.ps1" -Mode Backend -Action %ACT% %GAMEARG%
:backend_end
pause
goto menu

:crash
set "K="
set /p "K=Enable (on) or disable (off) automatic dumps? "
if /i "%K%"=="on" "%PS%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0trudlcport_diag.ps1" -Mode CrashDumps -Action on
if /i "%K%"=="off" "%PS%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0trudlcport_diag.ps1" -Mode CrashDumps -Action off
pause
goto menu

:zip
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0trudlcport_diag.ps1" -Mode Zip
pause
goto menu

:fixps
call :askgame
set "PY="
where py >nul 2>nul && set "PY=py -3"
if defined PY goto fixps_run
where python >nul 2>nul && set "PY=python"
if defined PY goto fixps_run
echo Python 3 not found: install it (python.org, with "Add to PATH") and try again.
pause
goto menu
:fixps_run
echo.
echo  Fixes the port pixel shaders rejected by native Direct3D 9 (backup in mods_backup_psfix).
if defined G goto fixps_g
%PY% "%~dp0fix_ps.py"
goto fixps_end
:fixps_g
%PY% "%~dp0fix_ps.py" --game "%G%"
:fixps_end
pause
goto menu

:fixps_undo
call :askgame
set "PY="
where py >nul 2>nul && set "PY=py -3"
if defined PY goto fixps_undo_run
where python >nul 2>nul && set "PY=python"
:fixps_undo_run
if defined G goto fixps_undo_g
%PY% "%~dp0fix_ps.py" --restore
goto fixps_undo_end
:fixps_undo_g
%PY% "%~dp0fix_ps.py" --game "%G%" --restore
:fixps_undo_end
pause
goto menu

:end
endlocal
