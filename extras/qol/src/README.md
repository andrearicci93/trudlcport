# TruQoL.asi 0.1.0 (minimal)

An ASI plugin for the PC `tru.exe` (Steam v1.1 Steamless output, image base 0x400000; the GOG exe normalised to it)
with two player options:

- **FrameLimit**: caps the frame rate (default 60 fps). The game's physics and cubes misbehave above 60 fps.
- **ThreadCap**: prevents the start-up crash on PCs with more than 31 logical CPUs (default 8).

It is a minimal line cut from TruQoL 0.1.8 (the full plugin in the fork, `src/asi/TruQoL`): only these two features.
**Each hook is written only when its feature is on**; nothing else in `tru.exe` is read or written (no FOV, camera
shake, intro skip, fixes or diagnosis code - in particular nothing at `0x5cb0a8` or `0x4a12b0`). Options are read once
at the game start.

## Files and install

| File | Where | Note |
|---|---|---|
| `TruQoL.asi` | next to `tru.exe` | built from `TruQoL.cpp` (below); loaded by the Ultimate ASI Loader the game ships as `binkw32.dll` |
| `TruQoL.ini` | next to `tru.exe` | optional; every key has the default shown in the sample |
| `TruQoL.log` | next to `tru.exe` | written by the plugin: a session header, one `loaded` line, one line per feature |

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
| `[TruQoL]` | `LogLevel` | 1 | 0 .. 2 | 0 errors, 1 one line per feature, 2 also a frame-rate line every 10 s |
| `[FrameLimit]` | `Enabled` | 1 | 0 / 1 | 1 = cap the frame rate; **0 = nothing patched** |
| `[FrameLimit]` | `MaxFps` | 60 | 20 .. 500 | frames per second |
| `[FrameLimit]` | `AutoOff` | 1 | 0 / 1 | 1 = do not wait when DXVK (as `d3d9.dll`) or dxwrapper with `LimitPerFrameFPS` > 0 already limits; 0 = wait anyway |
| `[FrameLimit]` | `SpinUs` | 0 | 0 .. 5000 | advanced: microseconds before a frame waited in a pause loop (0 = 600 with a high-resolution timer, 2000 without) |
| `[Startup]` | `ThreadCap` | 8 | 0 .. 31 | the game's CPU count sees at most this many threads (only when the PC has more); **0 = nothing patched** |

Invalid values are logged and replaced by the default.

## Patch sites

Every site is compared before anything is written; on a mismatch that feature stays off and the log says why. The same
list is `extras/qol/extra.json` (checked offline by `tools/extras_check.py`).

| Address | Bytes | Original | New | When | What |
|---|---|---|---|---|---|
| 0x5da247 | 5 | `e8 c4dcfbff` | `e8` + rel32 to `ClockStub` | `[FrameLimit] Enabled=1` | `call 0x597f10` (clock, running branch of the frame-time function 0x5da230) -> wait for the frame slot, then the game's clock |
| 0x5da684 | 5 | `e8 87d8fbff` | `e8` + rel32 to `ClockStub` | `[FrameLimit] Enabled=1` | the same call in the paused branch |
| 0x4a2238 | 6 | `ff15 a8e08300` | `e8` + rel32 to `CappedAffinity`, `90` | `[Startup] ThreadCap>0` | `call [0x83e0a8]` GetProcessAffinityMask of the CPU count 0x4a21d0 -> both masks capped to `(1 << ThreadCap) - 1` |

Read only (guards): 0x5da230 (34 bytes), 0x5da684 (21), 0x597f10 (22), 0x5da47c (30) for FrameLimit; 0x4a2238 (16),
0x4a2215 (13), 0x4a2455 (23), 0x4a235d (7), 0x47a0bb (20) for ThreadCap. At run time `CappedAffinity` reads the import
slot 0x83e0a8 (the resolved GetProcessAffinityMask) and calls it.

## How it works (evidence)

- **FrameLimit.** The frame-time function 0x5da230 (called once per frame by every main-state handler) reads the
  microsecond clock 0x597f10 at 0x5da247 (running) or 0x5da684 (paused branch), averages the last six deltas and
  stores dt = us / 33 333.33 to 0xe7f190 (1.0 = one 30 fps frame). Both calls go to `ClockStub`: wait until the next
  frame slot (high-resolution waitable timer, then a short pause loop - no busy core), then jump to the game's clock.
  The game measures the limited frame itself; no D3D function is hooked. `AutoOff`: at the first frame after the game
  has loaded `d3d9.dll` the plugin looks (read only) for DXVK (`DXVK_CONFIG_FILE` / `dxvk.conf` in the module; its
  `tru.exe` profile sets `d3d9.maxFrameRate = -60`, `dxvk.conf` and `DXVK_FRAME_RATE` are read) or dxwrapper
  (`LimitPerFrameFPS` in `dxwrapper.ini`).
- **ThreadCap.** The CPU topology count 0x4a21d0 (called once from WinMain) walks `mask = 1 << i` while
  `mask <= system mask`; the step 0x4a2455 `shl eax, cl` shifts modulo 32, so with bit 31 set (32 or more threads) the
  loop never ends and 0x4a235d writes past a 256-byte stack array (0xc0000409). `CappedAffinity` caps both masks only
  when the system mask has a bit at or above `ThreadCap`, so the loop ends. The plugins are loaded by the ASI loader at
  the CRT's first `GetStartupInfoA` (0x818255), before WinMain - early enough. 8 is the default because on a 36-thread
  PC 8 / 16 / 24 started and loaded, 25 and more hung at the first load, and more threads did not load faster.

## Tested

| Build | Core | Level | Result |
|---|---|---|---|
| Steam | exe chain stage 49 (`817b2ddc`) | offline | 12 / 12 sites match, no overlap or near with the patched core sites (`tools/extras_check.py`) |
| Steam | exe stage 50 (`31e73fc7`) | offline | 12 / 12 match, no overlap or near |
| Steam | fork build | in game | the same two features with the same sites in the full TruQoL 0.1.x (0.1.2 .. 0.1.8): frame limiter at 60 fps and ThreadCap 8 played since 2026-11-08 on a 36-thread PC. **0.1.0 itself not yet in game.** |

## Log lines (LogLevel 1)

    === <date time> TruQoL 0.1.0 session start (pid N) ===
    ... TruQoL 0.1.0 (minimal: FrameLimit + ThreadCap) loaded (enabled 1, log level 1; FrameLimit 1 / 60 fps / AutoOff 1 / SpinUs 0, ThreadCap 8)
    ... Startup ThreadCap: installed, 8 - GetProcessAffinityMask call 0x004a2238 ...
    ... FrameLimit: installed, 60 fps - the clock calls 0x005da247 / 0x005da684 ...
    ... Startup ThreadCap: CPU count 1 - ...            (when the game runs its count)
    ... FrameLimit: d3d9.dll = ... (no known limiter) ...   (first frame after d3d9.dll is loaded)
    ... FrameLimit: waiting with a high-resolution waitable timer, last 600 us as a short pause loop

With `Enabled=0` / `ThreadCap=0` the feature's line says `off ... nothing patched`.
