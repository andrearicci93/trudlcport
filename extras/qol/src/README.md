# TruQoL.asi 0.1.1 (minimal: frame limiter only)

An ASI plugin for the PC `tru.exe` (Steam v1.1 Steamless output, image base 0x400000; the GOG exe normalised to it)
with one player option:

- **FrameLimit**: caps the frame rate (default 60 fps). The game's physics and cubes misbehave above 60 fps.

It is a minimal line cut from TruQoL 0.1.8 (the full plugin in the fork, `src/asi/TruQoL`): only this feature.
**Its hook is written only when it is on**; nothing else in `tru.exe` is read or written (no CPU thread cap, FOV,
camera shake, intro skip, fixes or diagnosis code - in particular nothing at `0x4a2238`, `0x5cb0a8` or `0x4a12b0`).
Options are read once at the game start.

The CPU thread cap against the start-up crash on PCs with more than 31 logical CPUs was part of 0.1.0. It moves into
the core as an exe chain stage (the game does not start on such PCs without it, so it is not an optional extra). A
`[Startup] ThreadCap` key left in an old `TruQoL.ini` is ignored.

## Files and install

| File | Where | Note |
|---|---|---|
| `TruQoL.asi` | next to `tru.exe` | built from `TruQoL.cpp` (below); loaded by the Ultimate ASI Loader the game ships as `binkw32.dll` |
| `TruQoL.ini` | next to `tru.exe` | optional; every key has the default shown in the sample |
| `TruQoL.log` | next to `tru.exe` | written by the plugin: a session header, one `loaded` line, one line for the feature |

Remove: delete `TruQoL.asi` (and `TruQoL.ini`, `TruQoL.log`). The plugin patches only memory; no file of the game is
changed.

Build (MSVC, x86 Native Tools prompt):

    cl /nologo /LD /O2 /MT /W4 /EHsc /DNDEBUG TruQoL.cpp /Fe:TruQoL.asi /link /DLL kernel32.lib

The source is one file without other headers. In trudlcport it is `extras/qol/src/TruQoL.cpp`; in the fork the same
file is `src/asi/TruQoLMin/TruQoLMin.cpp` (built with `scripts/windows/Build-TruAsi.ps1 -Name TruQoLMin`, shipped as
`TruQoL.asi`).

## Options (`TruQoL.ini`, read once at the start)

| Section | Key | Default | Range | Meaning |
|---|---|---|---|---|
| `[TruQoL]` | `Enabled` | 1 | 0 / 1 | 0 = load but patch nothing |
| `[TruQoL]` | `LogLevel` | 1 | 0 .. 2 | 0 errors, 1 one line for the feature, 2 also a frame-rate line every 10 s |
| `[FrameLimit]` | `Enabled` | 1 | 0 / 1 | 1 = cap the frame rate; **0 = nothing patched** |
| `[FrameLimit]` | `MaxFps` | 60 | 20 .. 500 | frames per second |
| `[FrameLimit]` | `AutoOff` | 1 | 0 / 1 | 1 = do not wait when DXVK (as `d3d9.dll`) or dxwrapper with `LimitPerFrameFPS` > 0 already limits; 0 = wait anyway |
| `[FrameLimit]` | `SpinUs` | 0 | 0 .. 5000 | advanced: microseconds before a frame waited in a pause loop (0 = 600 with a high-resolution timer, 2000 without) |

Invalid values are logged and replaced by the default.

## Patch sites

Every site is compared before anything is written; on a mismatch the feature stays off and the log says why. The same
list is `extras/qol/extra.json` (checked offline by `tools/extras_check.py`).

| Address | Bytes | Original | New | When | What |
|---|---|---|---|---|---|
| 0x5da247 | 5 | `e8 c4dcfbff` | `e8` + rel32 to `ClockStub` | `[FrameLimit] Enabled=1` | `call 0x597f10` (clock, running branch of the frame-time function 0x5da230) -> wait for the frame slot, then the game's clock |
| 0x5da684 | 5 | `e8 87d8fbff` | `e8` + rel32 to `ClockStub` | `[FrameLimit] Enabled=1` | the same call in the paused branch |

Read only (guards): 0x5da230 (34 bytes), 0x5da684 (21), 0x597f10 (22), 0x5da47c (30).

## How it works (evidence)

The frame-time function 0x5da230 (called once per frame by every main-state handler) reads the microsecond clock
0x597f10 at 0x5da247 (running) or 0x5da684 (paused branch), averages the last six deltas and stores dt = us / 33 333.33
to 0xe7f190 (1.0 = one 30 fps frame). Both calls go to `ClockStub`: wait until the next frame slot (high-resolution
waitable timer, then a short pause loop - no busy core), then jump to the game's clock. The game measures the limited
frame itself; no D3D function is hooked. `AutoOff`: at the first frame after the game has loaded `d3d9.dll` the plugin
looks (read only) for DXVK (`DXVK_CONFIG_FILE` / `dxvk.conf` in the module; its `tru.exe` profile sets
`d3d9.maxFrameRate = -60`, `dxvk.conf` and `DXVK_FRAME_RATE` are read) or dxwrapper (`LimitPerFrameFPS` in
`dxwrapper.ini`).

## Tested

| Build | Core | Level | Result |
|---|---|---|---|
| Steam | exe chain stage 49 (`817b2ddc`) | offline | 6 / 6 sites match, no overlap or near with the patched core sites, no clash with the other extras (`tools/extras_check.py`) |
| Steam | exe stage 50 (`31e73fc7`) | offline | 6 / 6 match, no overlap, near or clash |
| Steam | exe chain stage 49 | in game | 2026-12-13 with 0.1.0 (the same frame limiter code and sites, plus the thread cap): starts, the frame limiter installs at 60 fps. **0.1.1 itself not yet in game.** |
| Steam | fork build | in game | the same frame limiter with the same sites in the full TruQoL 0.1.x (0.1.2 .. 0.1.8), played since 2026-11-08 |

## Log lines (LogLevel 1)

    === <date time> TruQoL 0.1.1 session start (pid N) ===
    ... TruQoL 0.1.1 (minimal: FrameLimit only) loaded (enabled 1, log level 1; FrameLimit 1 / 60 fps / AutoOff 1 / SpinUs 0)
    ... FrameLimit: installed, 60 fps - the clock calls 0x005da247 / 0x005da684 ...
    ... FrameLimit: d3d9.dll = ... (no known limiter) ...   (first frame after d3d9.dll is loaded)
    ... FrameLimit: waiting with a high-resolution waitable timer, last 600 us as a short pause loop

With `[FrameLimit] Enabled=0` the line says `FrameLimit: off ... nothing patched`.
