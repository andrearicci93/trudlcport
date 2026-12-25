# Troubleshooting (players)

Steam Deck or Linux (Proton): see [STEAM_DECK.md](STEAM_DECK.md) (launch options, Steam Input, 60 fps, paths; not
yet tested with the port).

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
- On PCs with 32 or more CPU threads the original game crashes at the start. The `tru.exe` of this port fixes that.

## Crash at the start, now and then

The sound system of the game sometimes fails to start and the game does not check it. Start the game again.

## "A problem has occurred with your display driver"

Some graphics drivers refuse shaders that others accept. The shaders of this port are checked for the known forms, and it was
played on Windows' own Direct3D 9. If you still get this message, use DXVK and please send us the test below.

### Workaround: DXVK (or dgVoodoo2)

Both compile the shaders themselves and do not go through Windows' D3D9 validation.

- **DXVK**: from <https://github.com/doitsujin/dxvk/releases> copy `x32\d3d9.dll` next to `tru.exe`. To undo, delete it.
- **dgVoodoo2**: from <http://dege.fw.hu/> copy `MS\x86\D3D9.dll` next to `tru.exe`, plus [`tools/native_test/dgvoodoo/dgVoodoo.conf`](../tools/native_test/dgvoodoo/dgVoodoo.conf).

### Help us: run the native test v3 (2 minutes, changes nothing)

1. Copy the folder [`tools/native_test`](../tools/native_test) from the source code of the release to any place.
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
