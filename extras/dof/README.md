# TruDoF (extra `dof`, qol, off by default)

Depth of field as on the Xbox 360. The PC runs the same effect, but blurs with a radius about 3/8 of the Xbox one
(scale 0.75 instead of 2.0), which reads as a flat picture. TruDoF sets the Xbox scale; the installer sets the game's
own registry switches. Delete `TruDoF.asi` and the game is as before.

## What gates depth of field on the PC (exe chain stage 52, `c2b13f5f`)

Evidence level in brackets, words as in `AGENTS.md` ("offline" = read from the code or the data, not seen in game).

1. **Registry** (`HKCU\Software\Crystal Dynamics\Tomb Raider: Underworld\Graphics`, REG_DWORD, read at start by
   `0x51e120`, stored in the config block `0x890388`, copied to the device manager `[0xad75e4] + 0x15c`) [offline]:

   | Value | Needed | Device manager | Read at |
   |---|---|---|---|
   | `EnableFullscreenEffects` | 1 | `+0x181` | post-effect manager created only with it (`0x50808a`); effect update `0x516e98`; lookup texture `0x5174c9` |
   | `EnableDepthOfField` | 1 | `+0x182` | effect update `0x516e8b`; lookup texture `0x5174c0`; render-target pool `0x51cdb5` |
   | `DisableNonPow2Textures` | 0 | `+0x18d` | post-effect manager created only with 0 (`0x508093`) |
   | `UseLowResDepthOfField` | - | `+0x183` | read and saved, but no code reads `+0x183` (sweep of `.text`) |

   A missing value reads as 0. On the maintainer's PC all three are right (read 2026-12-14: 1 / 1 / 0, 1280x720),
   so the registry is not what makes his picture flat.
2. **Data** [offline]: the effect runs only while a scene or camera settings record (DTP, 0x31c0 bytes) with the byte
   `+0x130e` set is active - camera key flag bit 6 (`0x4547d0`) or the post-effect list `0x52c480` (up to 5 records,
   flushed each frame by `0x52c4c0` into `PCRenderDevice` vtable slot `+0x5c` = `0x5074e0`). In the converted DLC
   (baseline B319) 77 of 95 such records have `+0x130e` set; in the 6 DLC1 costume DRMs whose Xbox originals are local,
   the flag bytes equal the Xbox ones for all 180 records matched by their floats.
3. **Radius** [offline]: the draw `0x5177e0` blurs a half-resolution pyramid (`0x519f20`, up to 4 levels, level
   `ceil(r)`, the fraction blends two levels) with `r = blended [record + 0x1300] * [effect + 0x1330]` (`0x517948`).
   The effect constructor sets `[effect + 0x1330] = 0.75 * min(1, sqrt(width / 1280))` once, when the device is created
   (`0x517510 .. 0x517565`). So the scale is at its maximum from 1280 wide up: 720p is **not** weaker than higher
   resolutions (the hypothesis "the effect does not scale with resolution" is not what the code does), only widths
   below 1280 get less blur.
4. **Xbox** [offline, base `default.xex`]: the drawable takes the same blended `+0x1310` value times the float at
   `0x82053830` = **2.0** (`FUN_821c41f0` in the base decompilation; the control constants next to it equal the PC's:
   clamps 4.0 and 1.0, 524288.0). No registry or resolution term. The title update has the same code (TU
   decompilation, constant at `0x82053804`); its value was not read, because the TU image is not extracted here
   [hypothesis: also 2.0]. The Xbox draw that consumes the radius (`0x821c6698`) is not decompiled (VMX128), so that it
   maps `r` to pyramid levels like the PC is a hypothesis.

So, at 1280 wide, the PC radius is 0.75 / 2.0 of the Xbox one: blended `+0x1300` values of 1.5 .. 2.5 (typical in the
DLC records) give 1.1 .. 1.9 pyramid levels on the PC and 3 .. 4 (the maximum) on the Xbox.

## What the extra does

- **Installer**: sets the three registry values above (records the old ones; removing the extra restores them).
- **TruDoF.asi** (`Enabled=1`): the effect constructor's `fmul qword [0x8430c0]` (0.75) at `0x51755f` reads
  `RadiusScale` from the plugin instead (default 2.0). The resolution term stays. Nothing else is written; the
  constant 0.75 itself is not changed (other code may read it).

| Key | Default | Meaning |
|---|---|---|
| `[DoF] Enabled` | 0 | 1 = use `RadiusScale` (read once at start) |
| `[DoF] RadiusScale` | 2.0 | 2.0 = Xbox 360, 0.75 = PC as shipped; must be in (0, 4] |

## Build

    call extras\build_plugin.cmd dof TruDoF

## Checked offline

- `tools/extras_check.py` on stage 52 with every extra: 3/3 sites match, no overlap or near with the core patches, no
  clash.
- `extras/maptest.c` (stage 52 image in a suspended process): `Enabled=0` -> operand stays `0x8430c0` (0.75);
  `Enabled=1` -> operand points into the plugin, value 2.0 (1.5 with `RadiusScale=1.5`); `RadiusScale=9` -> refused,
  nothing written.

## To check in game (not done yet)

Steam, stage 52 core, 1280x720, registry as above:
1. `Enabled=0`: a DLC scene with a far background - note the look (screenshot).
2. `Enabled=1` (restart): log `on: blur radius scale 2.000 ...`; the same spot: the background is clearly softer.
3. Compare with an Xbox 360 capture of the same spot; `RadiusScale` can be tuned if the TU value turns out different.
