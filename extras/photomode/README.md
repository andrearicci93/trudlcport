# TruPhotoMode (issue #152)

Optional extra, category `enhancement` (the Xbox has no photo mode): off by default, ASI plugin on top of the core.
Written from scratch; TRLAU-menu-hook (GPL-3) only pointed at addresses, which are re-verified here, and no code is
taken from it.

Status: **0.1 (MVP)**: checked offline, and run once in game (Steam, core exe stage 49 `817b2ddc`): enter / leave,
freeze, camera controls and FOV work as described; **H (HUD) has no effect** (see the HUD rows below).

## 0.1 controls (`TruPhotoMode.ini`, `Enabled=1`)

| Key | Action |
|---|---|
| F10 (`ToggleKey`) | enter / leave the photo mode |
| Tab | orbit around Lara <-> free camera (the view stays where it is) |
| W / S | orbit: closer / farther; free: forward / back |
| A / D | orbit: around Lara; free: left / right |
| Q / E | orbit: target down / up; free: down / up |
| arrows | look (yaw / pitch) |
| Z / C, X | roll, reset roll |
| PgUp / PgDn (or numpad + / -) | narrower / wider field of view |
| Shift / Ctrl | fast / slow |
| H | HUD on / off - **no effect in 0.1** (wrong flag, see below) |
| Backspace | back to the framing at entry |

Speeds and the radius limit are measured in "initial camera distances" (the gameplay camera's distance from Lara on
entry), so no engine unit has to be known. Screenshots in 0.1: the plugin draws nothing, so Steam (F12) or the Windows
capture take clean shots; an own capture comes later. Outfits come with 0.2.

## What the photo mode does (plan)

A configurable key (and a pad combo) freezes the game, hides the HUD and hands the camera to the player; leaving
restores everything exactly. Camera: orbit around Lara (default) and free, with a radius limit, roll, FOV, speed,
reset. Image: depth of field, rule-of-thirds grid, letterbox. Lara: outfit switch (only inside the photo mode, restored
on exit), show / hide, single-frame step. Screenshot without the photo mode UI.

Outfits offered = every outfit the game reports as unlocked (`IsUnlocked`). An outfit unlocked by a cheat (for example
TruUnlockAll, #120) is offered too; the photo mode itself never bypasses an unlock. DLC 2 (player =
`lara_doppelganger`): no outfit switch until the return to the doppelganger is analysed.

## Engine sites

`tools/photomode_sites.py` disassembles every site and checks the instructions that give it its meaning; the manifest
`extra.json` is generated from it (`--write`). Levels as in `AGENTS.md`.

| Topic | Fact | Level |
|---|---|---|
| per-frame hook | `GAMELOOP_Process` 0x5dfbe0; the plugin hooks its first 11 bytes (the only code write) | offline |
| freeze | GameTracker 0xe7f088 + 0x30 = streamFlags; bit 0x1000 skips the timer step (0x5dfc2c) | offline |
| freeze | the game clears bit 0x1000 itself (0x5d479b, 0x5d4810): the plugin must re-assert it while active | offline |
| freeze | what it stops on screen (hair, cloth, particles, water) | hypothesis |
| outfits | costume database `[0xe7f338]`: count `+0x40`, 12-byte records at `[+0x44]` (+4 unlock id, -1 = always; +8 u16 object id) | offline |
| outfits | `IsUnlocked` 0x778c60 (native 0x79db30); the guard stops before 0x778c74, the TruUnlockAll site, so the two do not clash | offline |
| outfits | `SwitchPlayerCostume` 0x778ca0 (native 0x79db50) sets altPlayerObjectID `[0xe7f1cc]` = record +8 and jumps to the player switch 0x6f0a90 | offline |
| outfits | the player switch pumps the loader itself until the new object is in (0x6f0bcf loop), so the load ends inside the call | offline |
| outfits | therefore the switch also completes while the game is frozen | hypothesis (to test in game) |
| outfits | weapons are re-born with `INSTANCE_Post(player, 35, 0)` (0x5b3750) after the switch | hypothesis (TRLAU) |
| camera | `CAMERA_SetMode(11)` 0x5f39f0 switches the manager 0xe804f0 to the debug camera 0xe80de0; active camera `[0xe80534]` | offline |
| camera | restore of the gameplay camera: 0x5edf50, thiscall on 0xe804f0 (the game calls it at 0x5f2502) | offline |
| camera | debug camera layout: transform +0x10, inverse +0x50, position +0x90, fov +0xb0 | hypothesis (TRLAU) |
| camera | `Matrix::Build(euler)` 0x49dd70 is thiscall with one argument (`ret 4`), `OrthonormalInverse3x4(result, m)` 0x49be10 is cdecl; called on the core exe with the plugin's function types: stack balanced, orthonormal result, exact inverse | offline (`test/engine_math.cmd`) |
| camera | camera frame of that matrix: column 0 right, column 1 down, column 2 = view direction; euler x = pitch (-pi/2 level, 0 up), z = yaw; the engine's y angle also tilts the view, so the plugin rolls about column 2 itself | offline (`test/engine_math.cmd`) |
| player | player instance position = instance +0x20 (read by the player switch at 0x6f0b13) | offline |
| HUD | byte `[0xcdc9a0]` != 0 skips the draw function 0x5a4340; the game sets it itself at 0x774ac5 | offline |
| HUD | 0x5a4340 is the HUD draw | **refuted**: its only caller is the frame pump 0x5c5a30 and H changed nothing in game |
| HUD | the gameplay HUD is script driven (`hudscreenmgr`, `NtHUDScreenMgr`); how to hide it | open |
| player control | byte `[0x8ab4e6]` (1 = on, set at 0x5d5f45, cleared at 0x5d5f60) | offline |

Checks (offline): 29 sites PASS on Steamless `56d1ce2d`, core stage 52 `c2b13f5f` and B270 `2b7ee74c`; 24/24 FAIL on
the encrypted Steam exe; `--selftest` PASS (a changed byte turns a site red). `tools/extras_check.py` on the core exe:
OK, no overlap with the 153 patched core sites, no clash with the other open extras (aspect, dof, flashshadow,
motionblur, qol, skipintro, unlockall).

## Known clash outside the manifests

TRLAU-menu-hook hooks the same `GAMELOOP_Process` and installs its own D3D9 / ImGui hook. The plugin will detect it
and stay off rather than run two overlays.

Plugin checks (offline): builds with `/W4 /WX` (`extrasuild_plugin.cmd photomode TruPhotoMode`), imports only
KERNEL32 and USER32; loaded in a process that is not `tru.exe` it refuses at the first guard and installs nothing;
with `Enabled=0` it installs nothing. The guard table `src/TruPhotoMode_sites.h` is generated by
`tools/photomode_sites.py --header`, so the plugin and the manifest cannot disagree.
`test/engine_math.cmd EXE`: PASS on core stage 52 and Steamless; with the view sign flipped it reports FAIL.

## In-game test of 0.1 (owner, Steam, core exe stage 49 `817b2ddc`)

- F10: game frozen, Lara still, the view did not jump. Log at entry: gameplay camera `0x00E83860`, FOV 0.785 (pi/4),
  camera-to-Lara distance 1342 units; mode 11 made the debug camera `0x00E80DE0` active; F10 again restored the
  gameplay camera `0x00E83860` and the game ran on.
- camera controls and FOV: as described (owner: "the rest looks fine").
- H: no visible effect (the flag is not the HUD).
- still open: what the freeze stops on screen (hair, cloth, particles, water).

## Next steps

1. 0.2: a mouse panel (Dear ImGui, MIT) instead of most keys, and the real HUD switch.
2. Outfit switch on DLC 1 / base game with restore on exit. One in-game check.
3. DoF, grid, letterbox, pad.
4. DLC 2 doppelganger, after a dedicated analysis.
