# TruPhotoMode (issue #152)

Optional extra, category `enhancement` (the Xbox has no photo mode): off by default, ASI plugin on top of the core.
Written from scratch; TRLAU-menu-hook (GPL-3) only pointed at addresses, which are re-verified here, and no code is
taken from it.

**0.4** (offline, not yet run in game): depth of field set in the panel: focus on Lara or at a distance, sharp range,
blur (section "Depth of field (0.4)").
Status: **0.3** (offline, not yet run in game): an on-screen panel with the settings and a hint bar with the controls
(keyboard or pad glyphs), drawn in the present hook after the screenshot read (section "On-screen UI (0.3)").
**0.3.4** (offline): the hint bar also shows how to move and go down / up (WASD, Q / E; pad LS, LT / RT); the key that
brought the game's HUD back inside the photo mode is gone.
**0.3.3** (offline): frozen also stops water and other shader animation (the 0.3 test showed water still moving).
**0.3.2** (offline): a flash and a message when a photo is taken (section "Screenshots").
**0.3.1** (offline): the game's HUD and button prompts are hidden in the photo mode (section "HUD and button prompts
(0.3.1)").
**0.2.3** (offline): time controls reworked (T freeze / resume, R slow motion <-> normal, G one frame; see the controls
table). **0.2.2**: run in game (Steam, core exe stage 52 `c2b13f5f` + B320,
2026-12-18): enter / leave, pause-menu exit, F6 screenshot (1920x1080 PNG, nothing of the photo mode on it), mouse
look, effects that stay in place (the DLC 1 waterfall) and wall collision with sliding work. 0.1 was run once on stage
49 `817b2ddc` (enter / leave, freeze, camera, FOV; H (HUD) changed nothing, see the HUD rows). 0.2 added screenshots, slow motion and a
one-frame step, the pad (XInput, so also the Steam Deck), a radius limit and a key map off the TRLAU-menu-hook / TruMenu
keys; 0.2.1 made entering and leaving safe (section "Game state"); 0.2.2 fixes the free camera: effects drawn from the
camera position, collision, mouse (section "Camera fixes (0.2.2)"). Not yet run in game: slow motion / step, the pad
toggle, the Steam Deck.

## Game state (0.2.1)

- **Entry** only from plain gameplay: main state `[0xe7ed60]` = 1 (playing), game mode `[0xe7f143]` = 0 (running),
  Lara in control (`[0x8ab4e6]` = 1) and the freeze bit clear. Otherwise the key does nothing and the log says why
  (pause menu, level load / cinematic, no control, already frozen).
- **Leaving on its own**: when the pause menu opens (game mode 6, Start), a level load or a cinematic begins (main
  state not 1), or the player instance changes. So a save from the pause menu sees the game's own values: the photo
  mode is already off when the menu is up (offline logic; "save from the pause menu while in the photo mode, reload"
  is an in-game check).
- **What leaving gives back** is only what the photo mode itself changed, judged on the engine state at that moment,
  not on a copy taken at entry: the gameplay camera only while the debug camera is still active; the freeze bit only
  if the photo mode set it; the time scale only if it still holds the plugin's value; Lara's control only while the
  game plays or shows the pause menu (during a load or a cinematic the game owns it and switches it on itself at
  0x5d5f45); the render clock only if the photo mode stopped it and the pause menu is not open; the hidden flag only on the button prompts it set it on, while they still exist.
- **Faults**: an exception in the per-frame work switches the photo mode off for the session and leaves at once; if
  the camera restore faults too, the plain values (freeze, time scale, control) are still put back. On DLL unload
  the plain values are put back without engine calls.
- The game's own hide-UI byte (`0xcdc9a0`) is never written: the HUD draw is left out in the plugin's own call.
- With `Enabled=0` nothing runs and nothing is written (no log); with `Enabled=1` DllMain only reads the ini,
  compares the guard bytes and writes the two hooks; the screenshot folder is looked up on the first screenshot. The
  present guards are checked only with `Screenshot=1`.

## Controls (`TruPhotoMode.ini`, `Enabled=1`)

The default keys avoid TRLAU-menu-hook / TruMenu (F2-F5, F8, F9, F11) and Steam's screenshot key (F12). While the
photo mode is on, Lara takes no input (player control byte off), so the other keys do not reach her.

With `Ui=1` (default) the panel on the left lists the settings and the hint bar at the bottom shows the main controls
for the device used last (key caps after keyboard or mouse input, pad glyphs after pad input). **While the panel is
shown, the arrows and the D-pad drive it**: up / down select a row, left / right change its value (held: repeats after
0.4 s, then every 0.08 s). Rows: time (frozen / slow motion / normal), slow-motion factor (0.05 .. 1.00), field of
view (1 degree steps, 6 .. 149 degrees), roll (1 degree steps, through +-180), camera (orbit / free), move speed
(0.1x .. 8x), collision (on / off), screenshot size (25 .. 100 %). Panel changes last for the session; the ini is
never written. With the UI hidden (`UiKey` H, pad LB + Y) the arrows and the D-pad work as in 0.2 (look, roll, FOV).

| Key | Pad (XInput) | Action |
|---|---|---|
| F10 (`ToggleKey`) | L3 + R3 together (`PadToggle`) | enter / leave the photo mode |
| F6 (`CaptureKey`) | A | screenshot: the next frame to a PNG file (below) |
| T (`TimeKey`) | B | time: frozen <-> running at the chosen speed (entry: frozen; first resume: normal speed) |
| R (`SlowKey`) | LB + B | running speed: slow motion (`SlowMotion`, 0.25) <-> normal; from frozen it starts the world in slow motion |
| G (`StepKey`) | - | while frozen: let the game run one frame (ignored and logged while the world runs) |
| Tab | Y (without LB) | orbit around Lara <-> free camera (the view stays where it is) |
| W / S | left stick up / down | orbit: closer / farther; free: forward / back |
| A / D | left stick left / right | orbit: around Lara; free: left / right |
| Q / E | LT / RT (analog) | orbit: target down / up; free: down / up |
| arrows (UI hidden), numpad 8 / 4 / 6 / 2 (NumLock on) | right stick | look (yaw / pitch); `PadInvertY`, `PadLookSpeed` |
| arrows (UI shown) | D-pad (UI shown) | panel: up / down = row, left / right = value |
| H (`UiKey`) | LB + Y | hide / show the panel and the hint bar (0.3) |
| Z / C | D-pad left / right (UI hidden) | roll |
| X | - | reset roll |
| PgUp / PgDn (or numpad + / -) | D-pad up / down (UI hidden) | narrower / wider field of view |
| mouse (`Mouse=1`) | - | look (yaw / pitch); `MouseSpeed`, `MouseInvertY`; wheel up / down = narrower / wider field of view |
| Shift / Ctrl | RB / LB (held) | fast / slow |
| Backspace | X | back to the framing at entry (roll 0) |

Start and Back are left to the game: in the photo mode they would still open the pause menu / map. That is why the
pad's UI switch is LB + Y (LB, the "slow" modifier, only slows the camera while held; Y alone keeps orbit / free). The pad toggle
L3 + R3 also reaches the game for that one frame (in gameplay L3 and R3 are actions 23 / 24 of the PC input map,
set 1); whether that does anything visible is an in-game check. `PadToggle=0` turns the pad toggle off (the pad still
works inside the photo mode).

Speeds and the radius limit are measured in "initial camera distances" (the gameplay camera's distance from Lara on
entry), so no engine unit has to be known. `Radius=0` turns the limit off; far views can reach areas the game has not
streamed in. Outfits come with a later version.

## Screenshots

Two ways. The own PNG never has the photo-mode UI on it: the present hook reads the back buffer first and draws the
UI after the read (offline: `test/render_check.cmd`, case 3). Steam's shot is taken from the screen, so it has the UI
unless it is hidden (H / pad LB + Y) first:

| | Own PNG (`CaptureKey` F6, pad A) | Steam screenshot |
|---|---|---|
| Windows | `Pictures\Tomb Raider Underworld\PhotoMode\TRU_<date>_<time>.png` (the user's Pictures folder, `SHGetKnownFolderPath`) | F12 (Steam overlay on): Steam's screenshot library |
| Steam Deck / Linux (Proton) | the same path inside the game's Wine prefix: `~/.local/share/Steam/steamapps/compatdata/8140/pfx/drive_c/users/steamuser/Pictures/Tomb Raider Underworld/PhotoMode/` (`8140` = the game's Steam app id) - hypothesis, not yet seen on a Deck | Steam + R1 on the Deck, or F12: Steam's screenshot library (the Deck's gallery and upload) |

- Feedback (`ShotNotice=1`, 0.3.2): a short white flash when the frame is taken and, once the file is written,
  "PHOTO SAVED" with the file name for about 2.6 s (bottom right); "PHOTO NOT SAVED" with the reason when it is not.
  Drawn like the panel after the back buffer has been read, so never on that PNG, and also while the panel is hidden.
- `ScreenshotDir=` moves the PNG files: an absolute path, or a path relative to the game folder; `%VARIABLES%` are
  expanded. On a Deck a folder outside the prefix can be reached through Wine's `Z:` drive, e.g.
  `ScreenshotDir=Z:\home\deck\Pictures\TRU`.
- `ScreenshotScale` (0.1 .. 1.0) writes a smaller picture (box filter). A picture larger than the window is not
  possible: the capture is the frame the game renders (supersampling would need a device reset; not attempted).
- How: the capture key sets a request in the game loop; the hook on the engine's present (`0x524f20`) copies the back
  buffer of the swap chain it is about to present (`GetBackBuffer`, `StretchRect` first if multisampled,
  `GetRenderTargetData` into system memory), converts it to RGB and hands it to a worker thread that writes the PNG
  (stb_image_write, MIT / public domain, see `src/third_party/README.md`). Back buffer formats: X8R8G8B8, A8R8G8B8,
  A2R10G10B10, R5G6B5, X1R5G5B5, A1R5G5B5; any other is refused with a log line.
- The game's HUD and button prompts are on the picture only with `HideHud=0`.
- **Steam API (offline)**: the PC `tru.exe` (Steamless `56d1ce2d`, core stage 52 `c2b13f5f`) imports no
  `steam_api.dll` and holds no `Steam*` string: the Steam build is wrapped by SteamStub only. `ISteamScreenshots`
  (`TriggerScreenshot` / `WriteScreenshot`) is therefore not reachable from the game, and starting the Steam API from a
  plugin is out of scope. Steam's library gets only the overlay's own shots (F12, Steam + R1); on the Deck one back
  button bound to both the PNG key and Steam's screenshot gives both (layout below).
- The game has its own `Screenshots::*` tasks (Xbox Live sharing, `Screenshot%i.raw`); they are not used here.

## Steam Deck / Steam Input

The game reads the pad through XInput (`XInputGetState` of `xinput9_1_0.dll`, resolved at `0x4824f0`, read at
`0x484b70` for every pad, no focus test) [offline]. Steam Input on the Deck presents an Xbox 360 pad to the game, so
the pad bindings above work on the Deck as on a Windows PC with an Xbox pad. The plugin reads the same pad through the
same DLL (no new DLL; `PadIndex=-1` takes the first connected slot, probed at most once a second).

Recommended layout (XInput does not see the back buttons, so nothing in the game uses them):

| Deck control | Binding | Why |
|---|---|---|
| sticks, ABXY, D-pad, bumpers, triggers, View, Menu | Xbox 360 pad (Steam's "Gamepad" template) | the game's own bindings |
| L4 | keyboard F10 | photo mode on / off without L3 + R3 |
| R4 | keyboard F6 **and** "Take screenshot" (Steam system action) | one press writes the PNG and puts the shot into Steam's library |
| L5 | keyboard T | time: frozen / running |
| R5 | keyboard G | one frame |
| right trackpad | mouse (click = left button) | the game's first-run / launcher dialogs |

`steam_input/tru_photomode_deck.vdf` is that layout as a Steam Input config for the Deck (`controller_neptune`). It
is a **template written offline and not yet imported on a Deck** (hypothesis): copy it into
`~/.local/share/Steam/steamapps/common/Steam Controller Configs/<account id>/config/8140/`, or build the same layout by
hand in the game's controller settings (no file needed). Steam Input is reported to break the game on Proton for at
least one user; with Steam Input off, an XInput pad works with the plugin's pad map and the keyboard keys.

## On-screen UI (0.3)

### Route: Direct3D 9 in the present hook, not the engine's text

| Fact | Level |
|---|---|
| The engine has a text API: font pointer `[0x9de6d4]` (set at `0x4754b2` from game data; `tru.exe` holds no font file name), `SetCursor(x, y)` `0x474c90` (cdecl, writes `0x9de6e0 / 0x9de6e4`), scale `0x474d50` (cdecl, `0x9ce6b8 / 0x9ce6b4`), `PrintFormatted(text, backdrop)` `0x476bc0` (thiscall, `ret 8`), text width `0x4758c0`, line height `0x475870` | offline (code) |
| `PrintFormatted` only queues a record (bump allocator `0x474da0` in a 64 KB buffer `0x9ce6d0`, `len + 0x41` bytes); the font flush `0x476d80` draws the queue and resets it; it is called from `0x5bfd60`, the first call of the frame pump `0x5c5a30` (26 callers, also inside loads) | offline (code) |
| The engine has no proven 2D panel primitive: `DRAW_DrawQuads` `0x5bfb20` has one caller (`0x52c117`) and unknown flag / texture-page semantics; the `backdrop` byte of the text record (`+0x3c`) is unexplored | offline (code) |
| A queued text is drawn into the frame the next present shows, so keeping it out of the PNG would need the capture to skip the text one loop ahead, with a frame timing that is not proven | offline (code) + hypothesis (timing) |
| The present hook `0x524f20` already runs in game (0.2.1: F6 PNG), and inside it the capture runs before the UI draw in the same call: the UI is on screen and structurally never in the PNG | in game (hook), offline (ordering, `test/render_check.cmd`) |

So the UI is drawn with Direct3D 9 on the swap chain's back buffer inside the present hook, after the screenshot
read. TRLAU-menu-hook uses the engine's text on TR8 (another project's result, not checked here); the engine text
remains an option for a later version if the game's own menu font is wanted (the text API is the one the game's font
comes through; which font `[0x9de6d4]` holds in game is open).

### Look and drawing

| Fact | Level |
|---|---|
| Colours and placement follow the game's menu widgets: the dark band behind the button prompts is `b2000000` at UI y = 8.2 of +-12 (84 % of the height, prompts at 8.5), menu text `ffc0c0c0` (`docs/CATALOGS.md`, uibitmap / uitext init blocks); panel and band use `b2000000`, rows `c0c0c0`, the selected row white on a light bar; labels in capitals like the game's prompts | offline (data) |
| Text: a Windows font (`UiFont`, default Segoe UI, semibold, grey-scale anti-aliasing) rendered with GDI into an A8R8G8B8 `D3DPOOL_MANAGED` texture at run time (Latin-1 0x20..0x7e and the degree sign, arrows and a disc made analytically). No game file is read or copied. GDI32 is already imported by `tru.exe` | offline (code, build) |
| Pad glyphs: A / B / X / Y as round buttons in the Xbox colours, LB / RB / L3 / R3 and the D-pad as light rounded bars; keyboard keys as key caps with the configured key names (a remapped key shows its own name) | offline (`test/render_check.cmd` PNG files) |
| One `DrawPrimitiveUP` (XYZRHW, diffuse, one texture) per frame; size = 26 px font at 1080 lines x `UiScale`, scaled with the back buffer height | offline |
| Device state: a `D3DSBT_ALL` state block created and released per frame (so nothing of ours blocks a device `Reset`), plus the render targets and the depth surface (not in state blocks), put back on every path (`__finally`) | offline (`test/render_check.cmd`, case 1-3; the variant without the restore fails) |
| The font texture holds a reference on the device; it is released whenever the UI is not shown, the photo mode is left, the game window is not in front, or the device is lost, so the game can re-create its device (it does so on focus restore, #165) without ours keeping the old one alive | offline (render test: device refcount back to its base) + hypothesis (game behaviour on alt-tab with the UI shown) |
| The game loop builds the frame (values, selected row, hint glyphs) and hands it to the present under a lock (the present may run on another thread) | offline (code) |
| Nothing is drawn when the engine would not present (same test as the capture: `[dm + 0x10]`, byte `[dm + 0x15a]`, swap chain) | offline (render test, case 7) |
| An exception in the UI draw switches the UI off for the session (logged); the photo mode keeps working | offline (code) |

### Mouse in the panel

Not used: the game hides the cursor and re-centres it on every mouse move (`0x478f15`, section "Camera fixes"), so a
pointer has nothing to point at. The mouse keeps look and the wheel keeps the field of view.

## Depth of field (0.4)

The game draws a depth of field in every scene, but the scene's data keep it faint. Measured in a running game (owner's
log of the TruDoF probe, 2026-12-21, one scene): the blurred copy covers the picture with at most 36 % opacity, the
opacity reaches half of that only from about 8400 units on, and the focus values span the whole view. So only the far
background gets softer. The photo mode uses the same effect with its own values:

| Row | Values | Meaning |
|---|---|---|
| DEPTH OF FIELD | AS IN GAME, OFF, ON | OFF IN GAME OPTIONS = the game did not make the effect (its depth-of-field or fullscreen-effects option is off) |
| FOCUS ON | LARA, FIXED DISTANCE | on Lara the focus follows her when the camera moves |
| FOCUS DISTANCE | 20 .. 20000 units, 5 % a step | along the view; changing it leaves Lara and starts from where the focus is |
| SHARP RANGE | 2 .. 300 % of the focus distance | sharp in front of and behind the focus; the blur then grows over half a focus distance |
| BLUR | 10 .. 100 % | strength; does not depend on `RadiusScale` of TruDoF |

Changing one of the four lower rows while DEPTH OF FIELD is not ON switches it on first. The PNG has the effect (it is
drawn with the scene). `DepthOfField=0` leaves the effect alone.

| Fact | Level |
|---|---|
| Effect `PCColorDOFEffect`, two per effect manager (`+0xc`, `+0x10`): `0x517230` clears both for every scene, `0x516e70` adds the scene's records, `0x517570` queues the draw if byte `+0x131e` is set | offline (code) |
| Draw `0x5177e0`: half-size copy of the scene, blurred, drawn over the scene; opacity of a pixel = palette`[saturate((depth - near) / (far - near))]` x amount (pixel shader in the exe, linear filter, clamp). The palette can therefore blur in front of the focus as well as behind it | offline (code, shader disassembly) |
| The plugin fills in near = 0, far = end of the ramp, a 256-byte palette, amount 1 and the radius in the first effect and takes the blur out of the second, just before `0x517de0` queues the draws of the main scene (the scene that is current when the frame draw hands over the settings, `0x5da128`) | offline (code) |
| The blurred copy is taken before the scene's colour curves are applied, so it gets the same curves | offline (code) |
| Nothing is put back: the engine clears the effect for the next scene. Only the frame drawn right after a loop of the photo mode is changed | offline (`test/state_check.cmd`, case 9) |

Limits: the blur is one strength mixed in by opacity, so the start of the ramp looks like a soft veil, not like a lens;
sharp edges in front of a blurred background can have a faint halo. Both are properties of the game's effect.

`test/dof_check.cmd EXE`: the palette read like the shader follows the asked curve within 0.002; the exe's own finish and
drawable code run on the filled-in effect keeps every value, with and without colour curves; the variant that does not
switch the effect on FAILs.

In game: ON with FOCUS ON LARA: Lara sharp, the background clearly blurred, no change on Lara when orbiting; FOCUS
DISTANCE far: Lara blurred, the background sharp; F6: the PNG looks the same; leave: the picture as before; log line
`depth of field: drawn with focus ...`.

## Filters (design note, not implemented)

| Route | What it gives | Open points |
|---|---|---|
| A. Pixel shader in the present hook | Copy the back buffer (`StretchRect` into a texture), draw it back through a `ps_2_0` shader (black and white, sepia, contrast, vignette, grain) before the capture: the filter is on screen and in the PNG, independent of the engine; bytecode compiled offline and embedded (no D3DX at run time) | one copy per frame while a filter is on; the UI is drawn after it, so it stays unfiltered |
| B. The engine's own grading | The scene / camera settings records (DTP, `0x31c0` bytes) reach the post-effect list `0x52c480` (up to 5 records a frame, flushed by `0x52c4c0` into `PCRenderDevice` slot `+0x5c` = `0x5074e0`; TruDoF findings); per the maintainer's note a record also carries a tint at `+0x1308` and colour-curve flags next to the DoF fields `+0x1300 / +0x130e / +0x1310` (not read from code here). A photo-mode record in that list would be graded by the game itself | the tint / curve layout and who owns the list: hypothesis until read from code; the record also drives DoF |
| C. Gamma ramp (the #165 way) | `SetGammaRamp` changes the scan-out only | not in the back buffer, so not in the PNG: unsuitable for photos |

Proposal: A first (self-contained, testable offline with the same render harness: filter maths on a known scene), B as
research next to manual focus (TruDoF #143).

## What the photo mode does (plan)

A configurable key (and a pad combo) freezes the game, hides the HUD and hands the camera to the player; leaving
restores everything exactly. Camera: orbit around Lara (default) and free, with a radius limit, roll, FOV, speed,
reset. Time: frozen, slow motion, normal, one frame. Image: depth of field, rule-of-thirds grid, letterbox. Lara:
outfit switch (only inside the photo mode, restored on exit), show / hide. Screenshot without the photo mode UI.

Outfits offered = every outfit the game reports as unlocked (`IsUnlocked`). An outfit unlocked by a cheat (for example
TruUnlockAll, #120) is offered too; the photo mode itself never bypasses an unlock. DLC 2 (player =
`lara_doppelganger`): no outfit switch until the return to the doppelganger is analysed.

## Engine sites

`tools/photomode_sites.py` disassembles every site and checks the instructions that give it its meaning; the manifest
`extra.json` is generated from it (`--write`). Levels as in `AGENTS.md`.

| Topic | Fact | Level |
|---|---|---|
| per-frame hook | `GAMELOOP_Process` 0x5dfbe0; the plugin hooks its first 11 bytes | offline |
| freeze | GameTracker 0xe7f088 + 0x30 = streamFlags; bit 0x1000 skips the timer step (0x5dfc2c) | offline |
| freeze | the game clears bit 0x1000 itself (0x5d479b, 0x5d4810): the plugin must re-assert it while active | offline |
| freeze | the bit does not stop moving water; the particles of a waterfall do stop | in game (owner, 0.2.2 / 0.3) |
| freeze | the water moves on the render device's own clock (+0xfa4c, shader constant c53; also the clock of the water surface waves, device vtable +0x1c), advanced once a frame by 0x506f10 with the step 0x5bf840 computes; that step is 0 while byte `[0xdb94de]` is set, as the pause menu does (0x5d47ae sets, 0x5d4765 clears) | offline |
| freeze | since 0.3.3 the photo mode sets that byte while frozen: water, sky and other shaders stand still | offline; not yet seen in game |
| freeze | hair and cloth | hypothesis |
| time | GameTracker + 0x148 = `[0xe7f1d0]`: time scale, 1.0 at level init (0x5d3d25, its only write), multiplied into the frame time step `timeMult` `[0xe7f188]` in all three branches of the time step (0x5da3a0, 0x5da412, 0x5da49a); slow motion writes `SlowMotion` x the entry value and puts the entry value back | offline |
| time | slow motion and normal speed clear the freeze bit (Lara keeps no control); a game already frozen on entry stays frozen | offline (plugin logic) |
| time | what slow motion looks like (animation, physics, particles, sound) | hypothesis |
| outfits | costume database `[0xe7f338]`: count `+0x40`, 12-byte records at `[+0x44]` (+4 unlock id, -1 = always; +8 u16 object id) | offline |
| outfits | `IsUnlocked` 0x778c60 (native 0x79db30); the guard stops before 0x778c74, the TruUnlockAll site, so the two do not clash | offline |
| outfits | `SwitchPlayerCostume` 0x778ca0 (native 0x79db50) sets altPlayerObjectID `[0xe7f1cc]` = record +8 and jumps to the player switch 0x6f0a90 | offline |
| outfits | the player switch pumps the loader itself until the new object is in (0x6f0bcf loop), so the load ends inside the call | offline |
| outfits | therefore the switch also completes while the game is frozen | hypothesis (to test in game) |
| outfits | weapons are re-born with `INSTANCE_Post(player, 35, 0)` (0x5b3750) after the switch | hypothesis (TRLAU) |
| camera | `CAMERA_SetMode(11)` 0x5f39f0 switches the manager 0xe804f0 to the debug camera 0xe80de0; active camera `[0xe80534]` | offline |
| camera | restore of the gameplay camera: 0x5edf50, thiscall on 0xe804f0 (the game calls it at 0x5f2502) | offline |
| camera | debug camera layout: transform +0x10 (4x4; the plugin writes the position into its column 3 at +0x40), inverse +0x50, fov +0xb0 | hypothesis (TRLAU) |
| camera | `Matrix::Build(euler)` 0x49dd70 is thiscall with one argument (`ret 4`), `OrthonormalInverse3x4(result, m)` 0x49be10 is cdecl; called on the core exe with the plugin's function types: stack balanced, orthonormal result, exact inverse | offline (`test/engine_math.cmd`) |
| camera | camera frame of that matrix: column 0 right, column 1 down, column 2 = view direction; euler x = pitch (-pi/2 level, 0 up), z = yaw; the engine's y angle also tilts the view, so the plugin rolls about column 2 itself | offline (`test/engine_math.cmd`) |
| player | player instance position = instance +0x20 (read by the player switch at 0x6f0b13) | offline |
| present | `cdc::PCRenderContext::Present(src, dst, window)` 0x524f20, thiscall, `ret 0xc`, reached only through the vtable slot 0x84b864; it presents only while `[[0xad75e4] + 0x10]` == 0 and byte `[[0xad75e4] + 0x15a]` == 0, through the swap chain at `this + 0x40` (vtable +0xc = `IDirect3DSwapChain9::Present`); the plugin hooks its first 9 bytes and captures only when the same tests pass | offline |
| present | that swap chain's back buffer holds the finished frame at that point (HUD included) | hypothesis (in-game check) |
| pad | XInput bits -> engine pad codes (tables 0x844e40 / 0x844e78): Y 0, X 1, B 2, A 3, LB 6, RB 7, L3 8, R3 9, Start 10, Back 11, D-pad 12..15; the PC input map (generalbank DTP 47) binds every one of them (set 1 gameplay: A/B/X/Y = actions 14/13/12/11, LB/RB 21/22, L3 23, R3 24, R3 held 39; set 0: Start 9, Back 10; set 2: D-pad) | offline (data, code) |
| HUD | byte `[0xcdc9a0]` != 0 skips the draw function 0x5a4340; the game sets it itself at 0x774ac5 | offline |
| HUD | 0x5a4340 draws every script screen on the list `[0xcdc9e0]` (node +0 next, +4 screen; widgets' Render = vtable +0x84), called once a frame at 0x5c5a35 | offline |
| HUD | the HUD's root screen (`[[0xfae920] + 4] + 0x20`) is on that list | read in the running game (memory, read only) |
| HUD | leaving that call out hides health, weapons, hints and subtitles | offline; not yet seen in game |
| HUD | "H changed nothing" (0.1, which wrote `[0xcdc9a0]`) does **not** refute this, as an earlier version of this table said: the HUD's elements are hidden by the game outside combat, and whether the HUD was on screen in that test was not recorded | correction |
| HUD | the 2D batches (0xe49990, flushed by 0x5bfd60 just before) are effects, fades and movies, not the HUD: left alone | offline |
| prompts | the round prompts in the world are effects of an instance (object 52, `fx_saving_grab_prompt`), created only by 0x70cc50, which puts the handle {instance, id} on the list `[0xfae134]` | offline; list, id and object seen in the running game |
| prompts | instance +0x14 bit 0x800 = hidden: skipped by the effects draw (0x548c20) and the model draw (0x5c69f1); the game sets it itself (0x6e6f20) | offline; not yet seen in game |
| player control | byte `[0x8ab4e6]` (1 = on, set at 0x5d5f45, cleared at 0x5d5f60) | offline |
| game state | game mode `[0xe7f143]` (GameTracker + 0xbb): the pause menu opener 0x5d4780 clears the freeze bit (0x5d479b) and sets 6 (0x5d47a7); closing sets 0 (0x5d475c); the game loop tests 6 (0x5dfc1e) | offline |
| game state | main state `[0xe7ed60]`: 1 = playing (written at 0x5de9f0; the meaning from TRLAU-menu-hook's `MS_PLAYGAME`) | offline (address), hypothesis (meaning of the other values) |

Checks (offline): 40 sites PASS on Steamless `56d1ce2d`, core stage 52 `c2b13f5f` and B270 `2b7ee74c`; `--selftest`
PASS (a changed byte turns a site red); each of the 7 sites new in 0.2 and the 4 game-state sites new in 0.2.1 also
turns red with one changed byte.
`tools/extras_check.py` on the core exe: see the PR.

## Known clash outside the manifests

TRLAU-menu-hook hooks the same `GAMELOOP_Process` and installs its own D3D9 / ImGui hook. The plugin detects it and
stays off rather than run two camera tools.

Plugin checks (offline): builds with `/W4 /WX` (`extras\build_plugin.cmd photomode TruPhotoMode`); imports KERNEL32,
USER32, SHELL32 (`SHGetKnownFolderPath`, `SHCreateDirectoryExW`), ole32 (`CoTaskMemFree`) and, since 0.3, GDI32 (the
UI font), all already imported by `tru.exe`; Direct3D 9 is used only through the interfaces the game created and
XInput through the DLL the game loaded, so no new DLL is loaded. With `Enabled=0` it installs nothing. The guard table `src/TruPhotoMode_sites.h` is generated
by `tools/photomode_sites.py --header`, so the plugin and the manifest cannot disagree.
`test/engine_math.cmd EXE`: PASS on core stage 52 and Steamless; with the view sign flipped it reports FAIL.
`test/capture_png.cmd`: the screenshot path after the back buffer copy (format conversion X8R8G8B8 / R5G6B5, box
filter, PNG writer) on a synthetic frame, decoded and compared by `capture_png.py`: 3 / 3 PASS; with red and blue
swapped in the expected pattern 3 / 3 FAIL (harness check). The back buffer copy itself (D3D9) needs the game.
PNG write errors (short write, flush, close) delete the file and log it; the back buffer copy releases its surfaces on
every path, an exception included.
`test/state_check.cmd`: the engine globals in zeroed memory of a test image linked at 0x400000, the plugin source
compiled in: a fault in the loop still unfreezes, restores the time scale and control; pause menu -> control back;
cinematic -> control left to the game; a time scale the game changed is kept; entry refused in the pause menu, during a
load / cinematic, without control and while frozen; the hide-UI byte untouched: 14 / 14 PASS; a variant whose freeze
is not marked as the plugin's FAILs (harness check).

## Camera fixes (0.2.2)

### 1. Waterfall that follows the camera (`ViewSync=1`)

| Fact | Level |
|---|---|
| The "debug camera" `0xe80de0` (manager `0xe804f0` + `0x8f0`) has vtable `0x855c54`, RTTI `CinematicCamera` | offline (RTTI) |
| Camera record: transform `+0x10`, inverse `+0x50`, position `+0x90` (input of SetPosition `0x5ef020`), euler `+0xa0`, fov `+0xb0`, view position `+0xc0` (= transform column 3). SetRotation `0x5ef0e0` ends with inverse, `+0xc0` = column 3, `+0xa0` = EulerOf(transform) `0x5e1cb0` | offline (code) |
| Mode 11 (`0x5f2ba0`, guard `0x5f2bda`) sets that camera to position 0 and rotation 0 through those setters; the plugin then writes only transform, inverse, fov, so `+0x90/+0xa0/+0xc0` stay at the world origin / rotation 0 | offline (code) |
| `0x5f3df0`, called by `GAMELOOP_Process` at `0x5dff14` (after the plugin's hook), builds the view global `0xe804a0` from the active camera: rotation from the inverse, translation `0xe804d0` = -(vtable `+0x30` = `+0xc0`) through that rotation | offline (code) |
| The world draw `0x5d9f90` hands `0xe804a0` to the effects (`0x5462d0`, `0x548cf0` -> `0x53e320`, `0x5346a0` ...). In the photo mode these are drawn as if the camera stood at the origin: they turn with the view but do not move with the photo camera's position = "the waterfall moves with the camera" | offline (code) + hypothesis (that the DLC 1 waterfall is such an effect) |
| Fix: every loop `Apply()` also writes `+0x90` = position (w kept), `+0xc0` = transform column 3, `+0xa0` = the engine's `EulerOf(transform)` (stdcall use: `result, matrix`, `ret 8`, ecx overwritten before use) - what the camera's own setters write | offline |
| `test/engine_camera.cmd`: EulerOf of the plugin's matrix, rebuilt by the engine's camera builder `0x5eda10`, gives the plugin's matrix back (6 cases incl. roll, max 3.2e-4, the engine's own precision); stack balanced; with the yaw moved by 0.1 every case fails (harness check) | offline |
| Nothing to restore on leave: the game re-sets these fields at every mode 11 entry, and `0xe804a0` is rebuilt every loop from the active camera (the gameplay one after the restore) | offline (code) |
| Side effects of a correct `0xe804a0` on anything else that reads it (sound listener?) | hypothesis |

### 2. Collision (`Collision=1`, `CollisionMargin=0.03`)

| Fact | Level |
|---|---|
| Segment query `0x493330`: `bool __cdecl Query(flags, const vec4 *from, const vec4 *to, result *out, instance *ignore)`; returns `out[0] != 0` (1 terrain, 2 instance); `out+0x10` hit point, `out+0x20` normal; 120+ callers | offline (code) |
| The game's camera line of sight `0x5e8dd0` calls it with `0x302c5981`, ignore 0, caller cleans `0x14`, and returns hit + margin * normal; ExplorationCamera (vtable `0x855d04`) uses it with margin `[esi+0x110]` (`0x5f5454`) | offline (code) |
| `test/engine_camera.cmd`: `Query(0, ...)` (no world needed): returns false, `out[0] = 0`, stack balanced (cdecl, 5 args). A real hit needs a loaded level | offline / in game |
| Plugin: same flags, ignore 0, 16-byte aligned vec4s. Orbit: Lara (+ half the lift, at least 5 % of the entry distance) -> orbit target -> camera, each leg stopped `margin` before a hit on the segment; the orbit distance is kept, only the shown position comes in. Free: from the last shown position to the new one, stop before the hit, then one slide along the surface (second cast). A hit point not on the segment is ignored. Tab orbit -> free keeps the shown position | offline (plugin logic) |

### 3. Mouse (`Mouse=1`, `MouseSpeed=1.0`, `MouseInvertY=0`)

| Fact | Level |
|---|---|
| No DirectInput / raw input in `tru.exe`. Window proc `0x478bc0`: WM_MOUSEMOVE with hidden cursor sends the offset from the client centre to the input and `SetCursorPos` back to the centre (`0x478f15`); WM_MOUSEWHEEL -> `0x482950` | offline (code) |
| So `GetCursorPos` polling from the game loop sees the re-centred cursor (no delta): a subclass is needed | offline (code) |
| Game window: `CreateWindowExW` -> `[0x9eede8]` (`0x47917e`), Unicode | offline (code) |
| Plugin: on entry `SetWindowLongW(GWL_WNDPROC)` on that window (checked: valid, our process); WM_MOUSEMOVE adds (message position - last position), calls the game's proc, then takes the cursor position after it (the re-centred one) as the next reference; WM_MOUSEWHEEL is kept from the game (notch = FOV x 0.92, up = narrower). Used only while the game is in front. On leave (and DLL unload) the old procedure goes back only if ours is still first, else it stays in the chain inactive (logged). No new DLL (USER32 only) | offline (code, build) |

Offline checks: `tools/photomode_sites.py` 55 sites PASS on stage 52 (15 new, each turns red with one changed byte);
`test/engine_camera.cmd` PASS (EulerOf round trip through the engine camera builder, Query stack balance; a yaw moved
by 0.1 fails every case); `test/state_check.cmd` 14 / 14 PASS with the 0.2.2 source (leave / restore unchanged).

UI checks (0.3, offline):
`test/ui_check.cmd`: the panel logic compiled alone (`src/TruPhotoMode_ui.h`): rows wrap, every value stops at its limit
or wraps (time, camera, collision, roll), ini values off the grid move to their neighbour, the camera row reports one
switch, hint bars for keyboard / pad with the configured keys, PadToggle=0 drops the pad exit hint, device choice, key
repeat timing: 49 / 49 PASS; the variant with the limits switched off (`/DTRU_UI_BREAK_CLAMP`) FAILs.
`test/render_check.cmd`: a Direct3D 9 HAL device on a hidden window (1920x1080), the plugin source compiled in, the
real `PresentDetour` with a fake render context: panel and band = scene under alpha `b2`, selected row lighter, title
and hint text drawn, pixels outside untouched, pad frame with a green A, every sentinel state back (render target,
depth surface, viewport, render / stage / sampler states, texture, FVF); screenshot requested on a UI frame: the screen
has the panel, the PNG equals the scene pixel for pixel (`render_check.py`); nothing drawn when hidden, after leaving,
in the background or when the engine skips the present, and the font texture released each time (device refcount):
26 / 26 PASS (+ 2 / 2 in `render_check.py`); the variant without the state restore (`/DTRU_UI_BREAK_RESTORE`) FAILs.
The PNG files are left in `build/extras/photomode/test/render_check/` (`ui_keyboard.png`, `ui_pad.png`).
`tools/photomode_sites.py`: 55 sites PASS on stage 52 (no new site: the UI uses the present hook of 0.2; its three
guard sites now apply with `Screenshot=1` or `Ui=1`), `--selftest` PASS. `test/state_check.cmd`, `test/capture_png.cmd`,
`test/engine_math.cmd`, `test/engine_camera.cmd`: PASS with the 0.3 source.

## In-game checks for 0.3 (to do; Steam, report the log)

1. Log at start: `TruPhotoMode 0.3 ... Ui 1 (scale 1.00, key 0x48, font Segoe UI)`; no `ui: nothing drawn` line.
2. F10: the panel (left) and the hint band (bottom) appear with key caps; the band sits where the game's own prompt band
   sits in its menus. Arrows: up / down move the white bar, left / right change the value; FIELD OF VIEW and ROLL change
   the view at once; TIME switches frozen / slow / normal; CAMERA keeps the view; holding left / right repeats.
3. Pad: touch a stick or a button: the band switches to pad glyphs (A green, B red, LB + Y, L3 + R3). D-pad drives the
   panel; LB + Y hides / shows the UI and does not switch orbit / free; Y alone still switches.
4. F6 (and pad A) with the UI shown: the PNG has no panel and no band. F12 (Steam) with the UI shown: the Steam shot
   has it (expected); with H first it does not.
5. H: UI gone, arrows look again, D-pad rolls / zooms again; H again: back. Start (pause menu): the UI is gone with the
   photo mode; F10 again: it is back.
6. Watch for: the panel darkening frame after frame (would mean the game does not redraw that area), flicker, a missing
   UI under dgVoodoo, text size at other resolutions (`UiScale`), alt-tab and back with the UI shown (the game
   re-creates its device: no crash, UI back), any `exception` line.

## HUD and button prompts (0.3.1)

Two screenshots of 0.3 (owner, Steam, 2026-12-21) showed the round hand prompt in the world and the health / weapon
HUD on the picture. 0.3.1 hides both while the photo mode is on, on screen and in the PNG (`HideHud=1`; no key shows them inside the photo mode, 0.3.4):

- HUD: the call at 0x5c5a35 goes to the plugin, which leaves the draw out only in main state 1 and only in the one
  frame drawn right after a loop of the photo mode, so a loading screen keeps its text.
- Prompts: every loop sets the engine's hidden flag on the live prompts of the list and remembers which; leaving
  takes it off those only, and only while the instance is still the same one.

Offline: `test/state_check.cmd` cases 7 and 8. In game, still to do: a prompt (climbable ledge) and the HUD (weapon
drawn) are gone in the photo mode and in the PNG, and both are there after leaving; the log has one
`prompt hidden` line per prompt.

## In-game test of 0.2.1 / 0.2.2 (owner, Steam, core exe stage 52 `c2b13f5f` + B320, 1920x1080, 2026-12-18)

- 0.2.1: F6 wrote `Pictures\Tomb Raider Underworld\PhotoMode\TRU_<date>.png` (1920x1080, the frame on screen, no
  photo-mode text); Start in the photo mode left it (`leave (pause menu)`, control given back). Free camera: went
  through walls, and the waterfall of the first DLC 1 room moved with the camera.
- 0.2.2: the waterfall and the other effects stay in place; the camera stops at walls and slides along them; mouse
  look works; the log shows the window subclassed on entry and given back on leave, no exception line.

## In-game test of 0.1 (owner, Steam, core exe stage 49 `817b2ddc`)

- F10: game frozen, Lara still, the view did not jump. Log at entry: gameplay camera `0x00E83860`, FOV 0.785 (pi/4),
  camera-to-Lara distance 1342 units; mode 11 made the debug camera `0x00E80DE0` active; F10 again restored the
  gameplay camera `0x00E83860` and the game ran on.
- camera controls and FOV: as described (owner: "the rest looks fine").
- H: no visible effect (whether the HUD was on screen at that moment was not recorded; see the HUD rows).
- still open: what the freeze stops on screen (hair, cloth).

## In-game checks still to do

1. F6 with dgVoodoo (native D3D9 done, above).
2. T / pad B: slow motion runs the world at about a quarter speed; then normal speed; then frozen again; F10 leaves
   with the game at normal speed. G while frozen advances one frame.
3. Pad: L3 + R3 enters and leaves; does L3 + R3 trigger anything in gameplay (actions 23 / 24)? Sticks, triggers,
   D-pad and A / B / X / Y as in the table; does the view jitter (that would mean the debug camera reads the pad too)?
4. Steam Deck (when available): the Steam Input template imports; L4 / R4 work; the PNG lands in the prefix path.
5. `ViewSync=0` brings the moving waterfall back (proves the lever); `Collision=0` passes through walls; `Mouse=0`
   logs no subclass lines; wheel zoom; `MouseInvertY=1`.
6. Game state: F10 in the pause menu, during a cinematic and on a loading screen does nothing (log says why); Start
   in the photo mode leaves it and the pause menu works; save from that pause menu, reload: Lara moves, the game is not
   frozen, normal speed. Slow motion into a scripted event: control after it as without the photo mode.

## Next steps

1. 0.3 / 0.3.1 in game (checks above); later the game's own font through the engine text API, if wanted (route table above).
2. Depth of field (0.4) in game (checks in its section).
3. Filters and frames (design note above): colour (black and white, sepia, contrast), vignette, grain, letterbox
   ratios and a rule-of-thirds grid on screen only.
4. Outfit switch on DLC 1 / base game (only outfits `IsUnlocked` reports), restored on exit; DLC 2 doppelganger after
   a dedicated analysis.
