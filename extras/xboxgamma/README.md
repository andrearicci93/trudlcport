# TruXboxGamma (Xbox 360 colour profile, #154)

Optional extra, category `parity` (the Xbox 360 does it and the PC does not). Off by default; ASI plugin on top of
the core. It applies the Xbox 360 `DC_LUT` gamma ramp captured from a gameplay GPU trace, which makes the PC image
slightly darker (compressed shadows, near-linear highlights).

## Evidence (Xbox 360, Xenia GPU trace)

- Xenia canary built with `XENIA_ENABLE_GPU_TRACE=ON` (`canary_experimental@ff7fc3b`), running `OPEN-THIS.xex`
  (title `0x534307EC`) with `d3d12_edram_rov=false`, `draw_resolution_scale_x/y=1`.
- Single-frame gameplay trace `534307EC_6385.xtr` (`F4` during gameplay): 1 frame (1 swap), 1 `kGammaRamp` command at
  frame start (`0x1710`): 256 x `DC_LUT_30_COLOR` + 128 x 3 `DC_LUT_PWL_DATA`.
- A streaming trace started at game launch holds Xenia's linear default ramp (`0,4,8,12,...`); the gameplay trace
  holds the custom ramp below. The game sets it before / at gameplay.
- The 256 entries: R = G = B, strictly increasing, 255 non-zero; concave and below linear (compressed shadows,
  near-linear highlights). Not a standard transfer function (closest simple power `x^1.2` has max error ~19/1023;
  `x^2.2` is far off). 10-bit samples: `[0]=0`, `[64]=194`, `[128]=463`, `[192]=742`, `[255]=1023`
  (linear would be `0, 257, 513, 770, 1023`).
- `DC_LUT_PWL_DATA` is Xenia's untouched default (384/384 entries), `rw_component=0`; only the 256-entry table is
  game-set. No `VdSetGammaRamp` kernel call appears in `xenia.log`: the writes go to the GPU `DC_LUT` registers
  directly before the captured frame. The trace proves the gameplay-frame ramp state, not the exact API call or
  timing that set it.
- PC D3D9 equivalent (16-bit): `out16 = round(v10 * 65535 / 1023)`:
  `[0,64,128,192,255] = [0, 12428, 29661, 47534, 65535]` (identity would be `i * 257`).
- The full 10-bit ramp (256 entries) is in the issue #154 comment
  https://github.com/andrearicci93/trudlcport/issues/154#issuecomment-7766384993 ; the 16-bit table the plugin uses is
  `kXboxGammaRamp256` in `src/TruXboxGamma.cpp`.

## What the plugin does

- Hooks the `Direct3DCreate9` export of `d3d9.dll` (the exe loads `d3d9.dll` lazily and resolves
  `Direct3DCreate9` by name), `IDirect3D9::CreateDevice` (vtable slot 16) and `IDirect3DDevice9::Reset` (slot 16;
  installed once per device vtable). No exe byte is written.
- On every successful `CreateDevice` it applies the selected ramp to the implicit swap chain with
  `IDirect3DDevice9::SetGammaRamp(0, D3DSGR_NO_CALIBRATION, ...)`: the captured Xbox ramp when enabled, the identity
  ramp (`i * 257`) when disabled. It always (re)applies on device creation: the game recreates its D3D9 device
  during gameplay and when regaining focus, sometimes with a new pointer.
- `SetGammaRamp` returns `void`, so the plugin reads the ramp back with `GetGammaRamp(0)` and logs the values at
  `[0, 64, 128, 192, 255]` to `TruXboxGamma.log`.
- Before hooking it compares two strings in the exe with the expected bytes and refuses to hook when they differ:
  `"Direct3DCreate9"` at `0x84b600` (16 bytes) and `"d3d9.dll"` at `0x84b610` (9 bytes). These are the guard sites in
  `extra.json`; the exe resolves the hooked export by these names (`0x5239e1` / `0x5239d0`).
- The toggle is polled with `GetAsyncKeyState` (press edge, 50 ms) and only acts while the foreground window belongs
  to `tru.exe` (`GetForegroundWindow` + `GetWindowThreadProcessId`), so pressing the key in another application
  does nothing. It works in the front end and in gameplay (the D3D9 device exists in both).

## Controls (`src/TruXboxGamma.ini`)

- `Enabled=0` (off by default). `1` applies the captured ramp from device creation.
- `ToggleKey=0x2D` (Insert by default; virtual-key code, any value 1..0xFE, otherwise Insert). Pressing it toggles
  between the captured ramp and the identity ramp.
- Insert is not bound in vanilla TRU, nor in TRLAU-menu-hook / TruMenu (`F2`-`F5`, `F7`-`F9`, `F11`, free-camera
  keys). An older 2023 TRAE-menu-hook fork uses Insert to toggle the HUD; if that hook is used, remap `ToggleKey`
  (for example `0x91` = Scroll Lock, which has a status LED on keyboards that have the key). Avoid F12 (Steam).

## Build / install

- `src\build.bat` (MSVC 2022 Build Tools, x86 target, `/W4 /WX /std:c++17`) builds `src\TruXboxGamma.asi`.
- Copy `TruXboxGamma.asi` and `TruXboxGamma.ini` next to `tru.exe`; the ASI loader next to ModLoader loads it.
- Uninstall: delete both files. No registry value, exe or data file is changed.

## Checks and test

### Offline (stage-52 core exe `c2b13f5f`)

- `python -I tools/extras_check.py <exe>`: `xboxgamma` OK - both guard sites match, no overlap with core patches;
  `--selftest` PASS.
- `src\build.bat`: builds clean with `/W4 /WX` (32-bit PE).

### In game (Steam 1.1, stage-52 core exe `c2b13f5f`, 2026-12-16, joeyxo-rgb)

- `Enabled=0` start: no ramp applied at the startup `CreateDevice`; guard passed, `Direct3DCreate9` /
  `CreateDevice` / `Reset` hooked.
- Insert in the foreground game: `ApplyRamp(on)` read-back `[0,64,128,192,255] = 0,12428,29661,47534,65535`
  (captured ramp); Insert again: `ApplyRamp(off)` read-back `0,16448,32896,49344,65535` (identity); repeated toggles
  matched.
- Insert with another application in the foreground: `ToggleKey 0x2D ignored (game not foreground)`, no ramp change.
- Returning to the game: `CreateDevice dev=25B51020` (new device) -> `ApplyRamp(on)` with the captured ramp.
- Also verified: `Enabled=1` applies the ramp at startup, and `ToggleKey=0x91` remaps the toggle to Scroll Lock.
- Visual: the captured ramp renders slightly darker than the PC identity ramp (same ramp and apply logic, checked in
  gameplay by joeyxo-rgb with the earlier Scroll Lock build). Windows screenshot, OBS and Game Bar capture the
  framebuffer before the display LUT and show no difference; a phone video of the monitor showed the darker image
  (issue #154).

## Limits

- One gameplay frame was traced; the exact write timing / API call is not in the trace. Per-draw gamma flags
  (`RB_COLOR_INFO`) are not part of `kGammaRamp` and are not covered; this extra only reproduces the `DC_LUT` table.
- Tested in game only on the Steam 1.1 stage-52 core exe; the stock Steamless / GOG exe and the `Reset` path were
  not exercised in game.
- The D3D9 gamma ramp is applied at scanout after the framebuffer, so software capture on the PC cannot show it.
- The table is a 512-byte calibration table captured from the trace, not a game asset.
