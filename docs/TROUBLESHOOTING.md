# Troubleshooting (players)

## Lock the game to 60 fps

Tomb Raider: Underworld ties physics and camera to the frame rate (variable time step, one physics step per frame). Above 60 fps
boxes, ragdolls and physics puzzles can break, in the base game and even more in the DLC. Lock the game to **60 fps** with one of:

- in-game V-Sync on a 60 Hz display;
- the frame limiter of your GPU driver (NVIDIA Control Panel → *Max Frame Rate*, AMD *Frame Rate Target Control*) or RTSS;
- [dxwrapper](https://github.com/elishacloud/dxwrapper) with `LimitPerFrameFPS = 60`;
- dgVoodoo2 (see below), which also has an `FPSLimit` option.

## The game does not start

- Start it from the game folder (shortcut, Steam / GOG Galaxy or Explorer). Started with another working directory it
  looks for `BIGFILE.000` there and loops without a window.
- On CPUs with more than 31 threads the original game crashes in its CPU detection at start (a write past the end of
  the stack at `0x4a235d`). Exe chain stage 51 `threadcap` (B317) fixes this in the exe: the count then sees 8 threads
  on such a PC. With an older exe, start it with fewer threads: `start "" /affinity FFFF tru.exe` from the game folder.
  (Seen on a 36-thread CPU, Dec 2026.)

## "ERROR: Out of memory requesting ... bytes"

Seen in DLC 2 after a long session, at the door to the machine room or goo room. The game manages its memory in one block
of 256 MB, and after many areas no free piece is large enough. More RAM does not help. Exe chain stage 53 `heap512` (B323)
raises the block to 512 MB (checked offline, not played yet). With an older exe: save, restart the game and load the save.

## Crash when a save of the other DLC is loaded from the game

Seen with a DLC 2 save loaded while DLC 1 was played: both players are loaded at once and the game has too little room for
their animations. Exe chain stage 54 `animcap` (B328) doubles the room (checked offline, not played yet). With an older exe:
go back to the main menu first, or restart the game, and load the save there (not tested).

## The game closes while it loads after Lara's death

Seen twice in the water area of DLC 1 (`0x47abb7` in a crash report). It is a fault of the PC game that needs an exact number
of loaded things, so the same death mostly works. Exe chain stage 55 `releasewalk` (B330) fixes it (the change was played on
another exe, this exe is checked offline). With an older exe: start the game again and continue from the last checkpoint.

## "A problem has occurred with your display driver"

**What happened (20-21 Oct 2026).** A player with an AMD RX 9070 XT (Windows 11, Windows' own Direct3D 9) got this box. The native test showed why: the driver refused pixel shaders that use two forms the original PC game never uses.

- `cmp` with an abs/-abs constant source, for example `cmp r0, -|c221|, ...`;
- `sincos` whose destination is also its source.

**Status.** B133 fixed the 274 shaders of B132. The converter brought the forms back from B147, and B147-B268 contain 240 of them (DLC1 and DLC2). In **B269** they are rewritten (bit-equivalent in our shader VM), the converter is fixed, and a build gate blocks them. This is verified offline only, so please run the test below once on B269 or later.

### Workaround: DXVK (or dgVoodoo2)

Both compile the shaders themselves and do not go through Windows' D3D9 validation.

- **DXVK**: from <https://github.com/doitsujin/dxvk/releases> copy `x32\d3d9.dll` next to `tru.exe`. To undo, delete it.
- **dgVoodoo2**: from <http://dege.fw.hu/> copy `MS\x86\D3D9.dll` next to `tru.exe`, plus [`tools/native_test/dgvoodoo/dgVoodoo.conf`](../tools/native_test/dgvoodoo/dgVoodoo.conf).

### Help us: run the native test v3 (2 minutes, changes nothing)

1. Download `trudlcport-native-test-v3.zip` from the latest release (or use [`tools/native_test`](../tools/native_test)) and unzip it anywhere.
2. Close the game and **move DXVK/dgVoodoo away** for the test.
3. Double-click `RUN_TEST.bat` and paste the game folder.

It reads the shaders of your installed `mods\` and creates on your GPU, with the game's device flags:

- every shader;
- every vertex layout and texture format;
- the render-target and depth formats;
- the state blocks.

It works without the game or the port too, with synthetic probes only.

Send us (GitHub issue) **`trudlcport_native_result.zip`**. `SUMMARY.txt` inside it is a short version you can paste. The zip contains:

- GPU, driver version and date, Windows build, display mode;
- every rejected shader with its lib id, source DRM, size, MD5, HRESULT and the suspicious instruction.

Also tell us **when** the box appears: at start-up, in the menu, or in the DLC (where).

If the test reports 0 rejected port shaders and the box still appears, run `RUN_DRAW_TEST.bat`.

- It also draws with every shader and can reset the screen once.
- If the driver resets, `native_progress.txt` names the shader that was being drawn.
