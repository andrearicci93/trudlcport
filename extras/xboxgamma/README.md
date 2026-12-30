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

- Replaces the exe's in-memory `GetProcAddress` import slot (kernel32.dll, found from the PE import directory) so
  that `GetProcAddress(h, "Direct3DCreate9")` returns this plugin's hook; the real `Direct3DCreate9` (whichever
  `d3d9.dll` is loaded - system, dxwrapper, dgVoodoo, DXVK) is resolved by the exe's own call and called directly.
  No byte of `tru.exe` code or of `d3d9.dll` is written, so wrappers and overlays that patch the export keep
  working. Also hooks `IDirect3D9::CreateDevice` (vtable slot 16), `IDirect3DDevice9::Reset` (slot 16) and
  `IDirect3DDevice9::SetGammaRamp` (slot 21; `UINT iSwapChain, DWORD Flags, const D3DGAMMARAMP*`). The device
  vtable hooks are re-installed on every `CreateDevice`: d3d9 restores the vtable on device recreation (the game
  reuses the same pointer, but the slots no longer hold our hooks).
- On every successful `CreateDevice` it applies the selected ramp to the implicit swap chain with
  `IDirect3DDevice9::SetGammaRamp(0, D3DSGR_NO_CALIBRATION, ...)`: the captured Xbox ramp when enabled, the identity
  ramp (`i * 257`) when disabled. The game recreates its D3D9 device when entering gameplay and when regaining
  focus.
- While enabled, external `SetGammaRamp` calls are redirected to the captured ramp. Right after every
  `CreateDevice` the game sets its own PC ramp twice (logged values `[0,64,128,192,255] =
  0,15563,32001,48787,65535`), which otherwise overwrote ours at startup and on every focus regain. When
  disabled, external calls pass through unchanged.
- When the foreground returns to the game it also re-applies the selected ramp if enabled. The existing 50 ms
  thread (also used by the optional toggle key) watches foreground transitions: the Windows-key path can regain
  focus without a device recreate, and in that case the display would otherwise stay on the desktop ramp. When the
  GDI fallback is on, the same thread restores the captured desktop ramp on foreground loss and re-applies on
  foreground regain.
- `SetGammaRamp` returns `void`, so the plugin reads the ramp back with `GetGammaRamp(0)` and logs the values at
  `[0, 64, 128, 192, 255]` to `TruXboxGamma.log`.
- Before hooking it compares two strings in the exe with the expected bytes and refuses to hook when they differ:
  `"Direct3DCreate9"` at `0x84b600` (16 bytes) and `"d3d9.dll"` at `0x84b610` (9 bytes). These are the guard sites in
  `extra.json`; the exe resolves the export by these names (`0x5239e1` / `0x5239d0`) through its `GetProcAddress`
  import slot (`0x83e08c`), which the plugin replaces in memory.
- No hotkey is needed or enabled by default: `Enabled` in `TruXboxGamma.ini` decides at start (the installer can
  show and change it through the `enabled` option declared in `extra.json`). An optional comparison hotkey
  (`ToggleKey`, default `0` = off) is polled with `GetAsyncKeyState` (press edge, 50 ms) and only acts while the
  foreground window belongs to `tru.exe` (`GetForegroundWindow` + `GetWindowThreadProcessId`), so pressing the key
  in another application does nothing. It works in the front end and in gameplay (the D3D9 device exists in both).
- `GdiFallback=1` (default in 0.2.2): besides the D3D9 ramp, `ApplyRamp` also sets the same table with GDI
  `SetDeviceGammaRamp` on the game monitor's display DC (`CreateDC("DISPLAY", monitor, ...)`, monitor from the
  game's focus window, primary display as fallback). It captures the desktop ramp once with `GetDeviceGammaRamp`,
  logs `GDI ApplyRamp(...) SetDeviceGammaRamp=ok|FAIL ... read[0,64,128,192,255]=...`, and restores the captured
  desktop ramp on foreground loss and process exit. `GdiFallback=0` keeps the 0.2.1 D3D9-only path.
  - Evidence (in game, one player report on an RTX 5050 laptop): the game created its D3D9 device with
    `Windowed=1`; in 0.2.1 the D3D9 read-back matched the captured ramp but the player saw no change. With
    `GdiFallback=1` the GDI call and read-back matched, the player saw the Xbox gamma, Insert toggled it, and the
    player reported the game stayed on the Xbox gamma after leaving with the Windows key and returning. The cause
    of the invisible D3D9 ramp on that machine is not proven (hypothesis: the D3D9 ramp did not reach the panel
    through that display path, for example hybrid/Optimus or windowed presentation).
- 0.2.2 also logs the module paths of `Direct3DCreate9`, `CreateDevice`, `Reset` and `SetGammaRamp` (wrapper
  detection), the adapter identifier and display mode, the monitor device, and the `CreateDevice` / `Reset`
  presentation parameters (`Windowed`, size, format, swap effect, flags, interval).

## Controls (`src/TruXboxGamma.ini`)

- Section `[Gamma]`. `Enabled=0` (off by default). `1` applies the captured ramp from device creation.
- `ToggleKey=0` (off by default: no hotkey; `Enabled` decides at start). Optional: a virtual-key code `1..0xFE`
  enables a comparison toggle between the captured ramp and the identity ramp; any other value (including `0`)
  disables it. `0x2D` = Insert, `0x91` = Scroll Lock (status LED on keyboards that have the key). It is meant for
  comparing ramps in game, not as the way to switch the extra (layouts differ, and pads / Steam Deck have no
  Insert).
- If a key is chosen: Insert is not bound in vanilla TRU, nor in TRLAU-menu-hook / TruMenu (`F2`-`F5`, `F7`-`F9`,
  `F11`, free-camera keys). An older 2023 TRAE-menu-hook fork uses Insert to toggle the HUD; remap `ToggleKey` if
  that hook is used. Avoid F12 (Steam).
- `extra.json` declares the `enabled` option for the installer settings panel (proposal in #156): id `enabled`,
  title `Xbox 360 colour`, type `bool`, default `false`, writing `TruXboxGamma.ini` section `Gamma` key `Enabled`.
- `GdiFallback=1` (default in 0.2.2): `1` also applies the selected ramp with GDI `SetDeviceGammaRamp` on the game
  monitor's display DC and logs the call and read-back; `0` uses only the D3D9 ramp (0.2.1 behaviour).

## Build / install

- Release asset `TruXboxGamma-0.2.1.zip` (tag `v0.2.1`, name and SHA-256 in `extra.json`) contains
  `TruXboxGamma.asi` and `TruXboxGamma.ini` at the zip root.
- Release asset `TruXboxGamma-0.2.2.zip` (tag `v0.2.2`, name and SHA-256 in `extra.json`) contains the 0.2.2
  `TruXboxGamma.asi` and `TruXboxGamma.ini` (`GdiFallback=1` default) at the zip root.
- `src\build.bat` (MSVC 2022 Build Tools, x86 target, `/W4 /WX /std:c++17`) builds `src\TruXboxGamma.asi`.
- Copy `TruXboxGamma.asi` and `TruXboxGamma.ini` next to `tru.exe`; the ASI loader next to ModLoader loads it.
- Uninstall: delete both files. No registry value, exe or data file is changed.

## Checks and test

### Offline (stage-52 core exe `c2b13f5f`; sites also checked on stage 57 and 62)

- `python -I tools/extras_check.py <exe>`: `xboxgamma` OK - both guard sites match, no overlap with core patches;
  `--selftest` PASS. On 2026-12-26 the same check passed on the stage-57 core exe `c1f86845` and the stage-62 core
  exe `074981bd` (current `main`): both guard sites match, no core-patch overlap or near site, no clash with the
  other extras on main (`dof`, `flashshadow`).
- `src\build.bat`: builds clean with `/W4 /WX` (32-bit PE).
- These checks cover the v0.2 source (no-hotkey default, `options` in `extra.json`, foreground re-apply,
  `SetGammaRamp` override); the v0.2 in-game results are below. v0.2.2: same guard sites; `build.bat` clean
  (`/W4 /WX`), ASI imports `GDI32.dll` (`SetDeviceGammaRamp`, `GetDeviceGammaRamp`), `GdiFallback` defaults to `1`
  (the shipped ini also sets `GdiFallback=1`), `extras_check.py --selftest` PASS, manifest valid. Release asset
  `TruXboxGamma-0.2.2.zip` (74,948 B, SHA-256
  `f5576100c66c6f39e5955201eccf9947b5359d8a544e02627f198e2ebc0b4267`) holds a fresh build of the pinned source:
  `TruXboxGamma.asi` 131,072 B, md5 `1b677d8916a125e2dae427d4f706ccab`, SHA-256
  `04dba6c5133523a07ae701b2f206976abaf5a36b3aa826f5387f0a02c7cc4dea`; `TruXboxGamma.ini` 1,193 B, SHA-256
  `16f7efd27a11d11a4e04ede71f7835b11f33ffd89d9c9fa9cd77543f614eb70a`. The D3D9-only path is available with
  `GdiFallback=0` (v0.2.1 behaviour).
- v0.2.1: `extras_check.py <exe>` `xboxgamma` OK and `--selftest` PASS, `build.bat` clean (`/W4 /WX`). The
  2026-12-18 test build was ASI md5 `42fa49672deaafe86f8db07961983aa8`. Release asset `TruXboxGamma-0.2.1.zip`
  (75,208 B, SHA-256 `3f513612f18f5bb0535f0d363fa6c668ca4204c98d72c10f61bf4f6c47b157a7`) holds a fresh build of
  the pinned source: `TruXboxGamma.asi` 128,000 B, md5 `48be58254c14b9a227e03badc9ab1fef`, SHA-256
  `b96e8d628939cd1eee9a92eeac2d5c8c8ecf89488bee96284c7c76229371e22d`; `TruXboxGamma.ini` 883 B, SHA-256
  `398337c6a84e9f97abba17414a1c0428f08d85123e89528201f1eeb75fd60cca`. Two rebuilds differ only in the PE
  timestamps. The 5-byte `Direct3DCreate9` export detour of v0.2 is removed: it crashed with dxwrapper as
  `d3d9.dll` (copied bytes not whole instructions) and with the system `d3d9.dll` plus Steam overlay on the owner's
  PC (crash inside the trampoline). The plugin now replaces the exe's `GetProcAddress` import slot (`0x83e08c`)
  instead and never writes to the export.

### In game (v0.2.2-diag, Steam 1.1, 2026-12-26, player report, RTX 5050 laptop)

- `Enabled=1 ToggleKey=0x2D GdiFallback=1` on an NVIDIA GeForce RTX 5050 Laptop GPU (system `d3d9.dll`,
  `\\.\DISPLAY1`, adapter display 1920x1080 165 Hz). `CreateDevice request: adapter=0/1 type=1 flags=0x00000050`;
  `CreateDevice params windowed=1 2x2 fmt=21 count=1 swap=1 interval=1`; Steam overlay wraps `CreateDevice`
  (`gameoverlayrenderer.dll`), `Reset`/`SetGammaRamp` are in system `d3d9.dll`.
- `GDI original ramp captured on \\.\DISPLAY1: 0,16448,32896,49344,65535`; `GDI ApplyRamp(on)`:
  `SetDeviceGammaRamp=ok err=0 GetDeviceGammaRamp=ok err=0 read[...]=0,12428,29661,47534,65535`.
  Insert toggled `GDI ApplyRamp(off)` read-back identity `0,16448,32896,49344,65535` and on again captured
  `0,12428,29661,47534,65535`; the player reported the Xbox gamma is visible with the GDI fallback. The D3D9
  read-back matched in every step. The player also reported that the game stayed on the Xbox gamma after leaving
  with the Windows key and returning. This is one RTX 5050 laptop; the desktop ramp while unfocused and the
  restore on clean exit were not reported.

### In game (v0.2.2, owner test, 2026-12-26, joeyxo-rgb)

- Owner tested the 0.2.2 test build (`Enabled=1`, `ToggleKey=0x2D`, `GdiFallback=1`) on their PC and reported it
  works fine. No log was saved for this run; the exact build/core exe and desktop-restore/exit steps were not
  recorded.

### In game (v0.2.1, Steam 1.1, stage-52 core exe `c2b13f5f`, 2026-12-18, joeyxo-rgb)

- `Enabled=1`, `ToggleKey=0`: log `TruXboxGamma 0.2.1 init. Enabled=1 ToggleKey=off (no hotkey)`, `Exe guard ok`,
  `Hooked GetProcAddress IAT slot 0083E08C orig=76ECF7F0`, `GetProcAddress("Direct3DCreate9") -> hook,
  real=742C4B20`, `Direct3DCreate9 called sdk=0x20` / `returned 0130BCE0`, `Hooked IDirect3D9::CreateDevice
  vt[16]`. Then `CreateDevice hr=0 dev=01376840`, `HookDevice`, `Hooked Reset` / `Hooked SetGammaRamp`,
  `ApplyRamp(on)` read-back `0,12428,29661,47534,65535`, then twice `SetGammaRamp overridden (enabled)`.
  The darker Xbox gamma was visible at the menu from startup.

### In game (v0.2, Steam 1.1, stage-52 core exe `c2b13f5f`, 2026-12-17, joeyxo-rgb)

- `Enabled=1`, `ToggleKey=0` default: init log `TruXboxGamma 0.2 init. Enabled=1 ToggleKey=off (no hotkey)`;
  Insert did nothing (no `ToggleKey` lines in the log).
- First runs without the `SetGammaRamp` hook: the image stayed on PC gamma at startup and after each Windows-key
  return, even though `ApplyRamp(on)` read-back showed the captured ramp. Insert once -> `-> disabled` (still PC
  image); Insert again -> `-> enabled` and the Xbox gamma appeared; Insert again -> PC gamma again. The log showed
  the game calls `SetGammaRamp` twice right after every `CreateDevice` with its own ramp
  (`0,15563,32001,48787,65535`), and d3d9 restores the device vtable on device recreation, so the game's PC ramp
  won at startup and on each return.
- Final code (external `SetGammaRamp` redirected to the captured ramp while enabled; device hooks re-installed on
  every `CreateDevice`): dark Xbox gamma from the start, and after three Windows-key out/back cycles it stayed on
  the Xbox gamma. Log after each `CreateDevice`: `HookDevice dev=... vt=...`, `Hooked Reset vt[16] orig=...`,
  `Hooked SetGammaRamp vt[21] orig=...`, `ApplyRamp(on)` read-back `0,12428,29661,47534,65535`, then twice
  `SetGammaRamp overridden (enabled): external flags=0x0 -> captured ramp`.
- Optional comparison key, `Enabled=1`, `ToggleKey=0x2D` (run on the same stage-52 core before the `SetGammaRamp`
  hook was added; the toggle uses the same `ApplyRamp` path): Insert in game gave
  `ToggleKey 0x2D pressed -> disabled` with `ApplyRamp(off)` read-back `0,16448,32896,49344,65535` (identity) and
  `-> enabled` with read-back `0,12428,29661,47534,65535` (captured ramp); repeated toggles matched.
- Cosmetic log line: before the first `CreateDevice` an initial foreground transition logs
  `ApplyRamp(on) dev=00000000 read[0,64,128,192,255]=0,0,0,0,0`; no device exists yet, no effect.

### In game (v0.1, Steam 1.1, stage-52 core exe `c2b13f5f`, 2026-12-16, joeyxo-rgb)

- `Enabled=0` start: no ramp applied at the startup `CreateDevice`; guard passed, `Direct3DCreate9` /
  `CreateDevice` / `Reset` hooked.
- Insert in the foreground game: `ApplyRamp(on)` read-back `[0,64,128,192,255] = 0,12428,29661,47534,65535`
  (captured ramp); Insert again: `ApplyRamp(off)` read-back `0,16448,32896,49344,65535` (identity); repeated toggles
  matched.
- Insert with another application in the foreground: `ToggleKey 0x2D ignored (game not foreground)`, no ramp change.
- Returning to the game: `CreateDevice dev=25B51020` (new device) -> `ApplyRamp(on)` with the captured ramp.
- Also checked in the log: `Enabled=1` calls `SetGammaRamp` at startup (log read-back only; visually the game's
  own ramp overwrote it until v0.2 redirected external `SetGammaRamp` calls), and `ToggleKey=0x91` remaps the
  toggle to Scroll Lock.
- Visual: the captured ramp renders slightly darker than the PC identity ramp (same ramp and apply logic, checked in
  gameplay by joeyxo-rgb with the earlier Scroll Lock build). Windows screenshot, OBS and Game Bar capture the
  framebuffer before the display LUT and show no difference; a phone video of the monitor showed the darker image
  (issue #154).

## Limits

- One gameplay frame was traced; the exact write timing / API call is not in the trace. Per-draw gamma flags
  (`RB_COLOR_INFO`) are not part of `kGammaRamp` and are not covered; this extra only reproduces the `DC_LUT` table.
- Tested in game only on the Steam 1.1 stage-52 core exe; the stock Steamless / GOG exe and the `Reset` path were
  not exercised in game.
- Focus changes: the ramp is re-applied on every device creation and when the game regains the foreground; while
  enabled, the game's own `SetGammaRamp` calls are redirected to the captured ramp. Verified in game 2026-12-17
  (v0.2, Steam 1.1, stage-52 core exe `c2b13f5f`): dark Xbox gamma from the start and after three Windows-key
  out/back cycles with `Enabled=1`, `ToggleKey=0`.
- v0.2: `ToggleKey=0` default (no hotkey), `Enabled` option declared in `extra.json`, foreground re-apply,
  external `SetGammaRamp` redirected to the captured ramp while enabled, device vtable hooks re-installed on every
  `CreateDevice`. Optional `ToggleKey=0x2D` toggles the captured/identity ramps in game.
- v0.2.1: `Direct3DCreate9` is hooked through the exe's `GetProcAddress` import slot; v0.2's 5-byte detour of the
  export crashed on the owner's PC with dxwrapper as `d3d9.dll` and with the system `d3d9.dll` + Steam overlay.
  v0.2.1 is verified in game on the Steam 1.1 stage-52 PC (system `d3d9.dll`); the owner's dxwrapper / overlay PC
  and other exes were not available here.
- v0.2.2: GDI `SetDeviceGammaRamp` on the game monitor's DC is on by default (`GdiFallback=1`). In game: the
  0.2.2-diag player report on one RTX 5050 laptop (Steam 1.1, stage-52 core exe `c2b13f5f`), and the owner's 0.2.2
  test build reported working fine (no log, exact build/core exe and desktop-restore/exit steps not recorded). Why
  the D3D9 ramp was invisible on that laptop is a hypothesis, not proven.
- The D3D9 gamma ramp is applied at scanout after the framebuffer, so software capture on the PC cannot show it.
- The table is a 512-byte calibration table captured from the trace, not a game asset.
