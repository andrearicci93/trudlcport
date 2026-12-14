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
4. **Xbox, base and title update** [offline]: the DoF drawable builder takes the blended `+0x1310` value of the effect
   times a float **2.0**, with no registry or resolution term:

   | | base `default.xex` | title update (`default.xexp` applied) |
   |---|---|---|
   | drawable builder (radius = `[+0x1310] * 2.0`, stored at drawable `+0x8c`) | `0x821c6300` | `0x821c41f0` |
   | constant 2.0 (`lfs f31`) | `0x82053830` | `0x82053804` |
   | draw (drawable vtable slot 1) | `0x821c6698` | `0x821c4588` |
   | radius -> kernel weights (`f1 = [drawable + 0x8c]`) | `0x821c7470` | `0x821c5360` |

   `xbox_dof_check.py` pairs the TU and base functions instruction by instruction: 230 and 402 instructions, every
   difference is a relocated address, and every relocated float load reads the same value in both images (2.0, 3.0,
   0.98, 1.0, 0.0, 0.000694). Negative control: a mismatched pair fails (217 shape differences). So the title update
   uses the same constant, 2.0, in the same code as the base exe.
5. **The Xbox consumes the radius differently from the PC** [offline, TU code `0x821c5360`, VMX128-free]. The Xbox
   clamps `r` to [0, 8], splits it into `floor(r)` and a fraction, and blends two rows of a table of one-sided Gaussian
   weights (`0x8205e2f8`, 8 floats per row, each row sums to 0.5) into 4 bilinear taps per side spaced 2 texels apart
   (the spacing is the same pooled 2.0 constant). Row `k` has a standard deviation of about 0.6·`k` texels (row 2: 1.1,
   row 4: 2.5, row 6: 3.4) and saturates at 3.8 texels (rows 8-9, 8 taps). The PC (`0x519f20`) instead clamps `r` to
   (0, 4], takes `ceil(r)` as a level of a half-resolution pyramid (each level halves the size again) and blends two
   levels with `(ceil(r) - r) * 255`. So `r` is a kernel width in texels on the Xbox and a pyramid level (a log2 scale)
   on the PC: the two scale constants, 2.0 and 0.75, are not in the same unit.

So the Xbox blurs DLC records with typical blended values of 1.5 .. 2.5 with `r` = 3 .. 5, a Gaussian of about 1.8 ..
3.0 texels, on a buffer whose size the Xbox draw sets up and which was not read here. Whether `RadiusScale = 2.0`
reproduces that look on the PC is a **hypothesis**: if the Xbox buffer is half resolution, a pyramid level `L` is
about a `2^L`-texel box (standard deviation about `2^L / 3.5`), which would put the matching PC scale nearer 1.0 .. 1.5
than 2.0. The in-game comparison below decides the value; `RadiusScale` is a setting for that reason.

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

- `xbox_dof_check.py BASE.bin TU.bin` (memory images of the player's own `default.xex`, and of it with
  `default.xexp` applied; file offset = VA - 0x82000000; `tools/ppcdis/ppcdis.c` built as `ppcdis.exe`): `RESULT PASS`,
  exit 0. With `--pair 821c41f0:821c6698:230` (mismatched functions) it fails, exit 1. The TU image used here has the
  image size (0x1280000) and entry point (0x82583178, a function start) of the title-update exe (version 0.0.2.3), as
  read from its XEX header.

## To check in game (not done yet)

Steam, stage 52 core, 1280x720, registry as above:
1. `Enabled=0`: a DLC scene with a far background - note the look (screenshot).
2. `Enabled=1` (restart): log `on: blur radius scale 2.000 ...`; the same spot: the background is clearly softer.
3. Compare with an Xbox 360 capture of the same spot, and try `RadiusScale` 1.0 and 1.5 as well: the Xbox and PC map
   the radius differently (point 5 above), so 2.0 is the Xbox constant, not a proven PC match.
