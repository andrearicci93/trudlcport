TRU DLC port - diagnostic tool for Windows
==========================================

What it is for
--------------
In the VM (Windows ARM + dgVoodoo2, slow) the port worked; on a real Windows PC two new defects appear:
the wall-run on the vein (DLC2) does not start, and the doppelganger's trousers are beige. This tool collects in
a few minutes the data needed to tell whether the cause is:
  - the installed FILES (different from the tested build, exe not patched, Steam restored the exe);
  - the FPS (low in the VM; here, without a cap, the game can run at 144+ fps and physics/wall-run break);
  - the graphics BACKEND (in the VM dgVoodoo2 -> D3D11; here the driver's native Direct3D 9: shaders/textures behave differently);
  - something else (extra mods, overlays, compatibility settings, Windows crashes).
It does not modify the game or the registry, except menu options 4 and 5, which ask first and can be undone.

How to use it
-------------
Unzip the folder wherever you like (NOT inside "Program Files") and double-click DIAG.bat.
At the end, each step creates/updates  trudlcport_diag_result.zip  (in the same folder): send me that file.

STEP 1 - FULL check (3-6 minutes, game closed)   [menu 1]
  Runs the offline check below AND the native Direct3D 9 test (shaders/textures on the GPU) and puts everything in one zip.
  (Menu 6 = quick offline check only.) The game folder is preset to:
  C:\Program Files (x86)\Steam\steamapps\common\Tomb Raider Underworld
  Checks Windows, GPU and driver, display (Hz), d3d9 backend (native/dgVoodoo/DXVK), exe (MD5 and port signatures),
  all 484 installed files against build B270_acqua, extra files in mods\, game settings,
  crashes and driver resets of the last 30 days, dxdiag. At the end there is a SUMMARY with the findings [!] / [i].

STEP 2 - LIVE check (game running)   [menu 2]
  1. Choose 2 and leave the window open. 2. Start the game from Steam (DLC2). 3. Play up to the vein.
  The tool ONLY READS the game memory (no injection) and writes a status line every 5 seconds:
  real fps, "vein(type 22) found", "attached". Keys:
     F6   marker: press it at the moment you try the wall-run (run + Shift + Space towards the vein),
          or when you see the beige trousers. It also takes a screenshot of the window. If the game is in full screen
          the screenshot may come out black: ALSO press F12 (Steam screenshot; I copy those during the offline check).
     F7   like F6 but with a full dump of the game (it freezes for 10-60 s, 1-3 GB file). Use it ONCE on the defect.
     (F9, F8, F5, F11, F2... are already used by the ModLoader debug menu: that is why F6/F7 are used.)
  If the game crashes, the dump starts by itself (if Windows shows the error window, do NOT close it right away).
  To finish: close the game (the tool stops by itself after 20 s) or press Ctrl+C in the window.
  Cross-check of the fps: also enable the Steam counter (Settings > In Game > FPS counter) and note the value.
  It asks for a free-text note: write what you saw (e.g. "beige trousers already in the menu", "vein in room X").
  Large dumps do NOT go into the zip: they are compressed separately (*.dmp.zip in the trudlcport_diag_out folder):
  send them to me via Drive/WeTransfer.

STEP 3 - A/B tests (the fastest way to find the cause)   [menu 4]
  After step 2, repeat the same test (trousers + vein) changing ONE thing at a time and note the result:
   a) option b (dgVoodoo2 as in the VM, FPS capped at 60): if the trousers are OK here and the vein works,
      the cause is the native backend and/or the fps. Then try a) without the cap to separate the two.
   b) go back to native with "c" and cap at 60 fps with the driver limiter (NVIDIA: Max Frame Rate;
      AMD: Frame Rate Target Control) or RTSS = 60: if the vein now works, it was the fps-dependent physics.
   c) "r" restores everything as before (puts back your original d3d9.dll / dgVoodoo.conf).
  Result to report for each test: trousers (ok/beige), vein (attaches/no), fps read in the LIVE summary.

Exe FIX   [menu 3]   (fully automatic)
  If the check says tru.exe is the ORIGINAL Steam one (MD5 b36da327...), the port is not complete: wall-run and other fixes
  cannot work. Menu 3:
   1. if tru.exe.unpacked.exe is missing or does not have the right MD5 (56d1ce2d...: typical when Steamless was used without
      the "Realign sections" option), REBUILDS it with Steamless (included in backends\steamless\sl.zip) using --realign;
   2. applies the port patch and verifies the final MD5 (2b7ee74c...);
   3. saves the backup (tru.exe.steam_original), updates trudlcport_install.json and runs the offline check again.
  Requires Python 3 (bsdiff4 installs itself if there is internet access). If the folder requires administrator rights, it
  restarts itself asking for them (or start DIAG.bat as administrator). Undo: python fix_exe.py --restore.
  If Steam verifies the files it puts the original exe back: run the fix again. If the antivirus blocks Steamless (it often flags it as
  "HackTool"), allow the file or exclude the folder: it is only used to remove the SteamStub protection from YOUR tru.exe.
  Steamless is by atom0s (github.com/atom0s/Steamless, personal use, do not redistribute the zip).

Optional
  Menu 5: enables Windows automatic dumps for tru.exe in C:\TRU_dumps\wer (requires administrator; "off" to remove them).

What to look at in the summary (if you want to get ahead)
  - "Real FPS ... ABOVE 60": cap at 60 before judging the wall-run.
  - "Exe IN MEMORY ... MISSING": the running exe is not the patched one -> reinstall (Steam may have restored it).
  - "BACKEND D3D9": native / dgVoodoo / DXVK.
  - "no vein ... was ever FOUND" or "found but never ATTACHED": where the wall-run stops.

Antivirus / SmartScreen
-----------------------
The tool reads the memory of the tru.exe process and compiles a small library in memory (TruLive.cs):
some antivirus programs flag this as suspicious. If Windows Defender blocks DIAG.bat/PowerShell: right-click the folder ->
Properties -> Unblock (downloaded files), or add the folder to the exclusions. The code is in plain text
(trudlcport_diag.ps1, TruLive.cs, DIAG.bat). If you do not want to use step 2, steps 1 and 4 work anyway.

Tool files
----------
DIAG.bat                 menu
fix_exe.py + tru.exe.bsdiff   exe fix (binary patch, no game data)
trudlcport_diag.ps1      logic (offline, backend, crash dumps, zip)
TruLive.cs               live game reader (read-only)
expected_B270_acqua.tsv  MD5s of the 484 files of the reference build
backends\steamless\sl.zip   Steamless 3.1 (atom0s) for the exe fix
backends\dgvoodoo_vm     D3D9.dll + dgVoodoo.conf identical to the VM (personal test use, do not redistribute)
native_test\             native Direct3D 9 test (version 3)
fps_check.py / Measure-Fps.ps1   real frames per second (below)
Get-TruDiagnosis.ps1     short troubleshooting report (below)

Real frames per second (fps_check.py, Measure-Fps.ps1)
-------------------------------------------------------
Overlays (Steam, driver) count Present calls; when a frame is presented twice they show twice the rate the game
renders. These two tools (same method, Python or PowerShell) record the game window with ffmpeg for a few seconds and
count how many recorded images differ from the one before. They only need ffmpeg (on PATH or passed as a path) and
change nothing. Game running in a level, move the camera the whole time, then:
  python -I tools\win_diag\fps_check.py --seconds 30
  powershell -ExecutionPolicy Bypass -File tools\win_diag\Measure-Fps.ps1 -Seconds 30
Output: "captured" = images ffmpeg could grab per second (the limit of the measurement), "distinct" = frames the game
really showed. Distinct clearly below captured = the game's real rate; distinct close to captured = at least that fast.

Short troubleshooting report (Get-TruDiagnosis.ps1)
----------------------------------------------------
One PowerShell script, nothing to install, read only. It finds the game (Steam libraries, GOG or -GameDir) and writes
one text report plus a zip: Windows, CPU and logical CPU count (32 or more needs exe stage 51 or /affinity), RAM, GPU
and driver, refresh rate; tru.exe md5 = original exe or exe chain stage, installed build of the port, d3d9 wrapper,
plugin loader and .asi plugins; the save folder (names, sizes and dates only); crash dumps, Windows error events for
tru.exe and display driver resets; and, while the game runs and ffmpeg is there (on PATH, or the one the installer
keeps in build\tools), the real frame rate (camera moving) and the gaps between two new images: the longest, how many over 50 and 100 ms, and when the longest five were. The
recording has at most 60 images per second, so shorter stutters are not seen, and a camera that stands still looks
like a gap. Times in which the recording itself had no image are listed apart.
  powershell -ExecutionPolicy Bypass -File tools\win_diag\Get-TruDiagnosis.ps1
  ... -FpsSeconds 60                record the game longer (default 15 seconds)
  ... -FpsVideo <file>              measure a video of the game instead of the running game
  ... -IncludeDumps                 also copy the newest crash dumps into the zip
  ... -HashList <file>              another exe hash list (default: docs\data\exe_hash_list.tsv of this checkout)
  ... -EnableCrashDumps -Apply      administrator PowerShell: Windows writes full dumps of tru.exe from now on
  ... -DisableCrashDumps -Apply     undo that
The report writes %USERPROFILE% instead of your user folder, but it lists your save names and hardware: read it
before you post it.
