# TruDoF (extra `dof`, qol, off by default)

The PC runs the same depth-of-field effect as the Xbox 360, but blurs less. TruDoF makes the blur about as wide as on
the Xbox (`RadiusScale`, 1.15 instead of 0.75); the installer sets the game's own registry switches. A second option,
`Cinematic`, focuses on the character in cutscenes: that is an **addition** (enhancement), the Xbox does not do it. Both
are off by default. Delete `TruDoF.asi` and the game is as before.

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

6. **The scale that matches the width** [offline, partly a model]. Both consoles blur a half-resolution copy (the Xbox
   pixel shader at `0x827110a4` takes 8 taps, 4 pairs). `blur_width.py` computes the Xbox width from the table in the
   exe and estimates the PC one (each pyramid level as a box, then a tent for the enlargement). In pixels of the
   half-resolution copy, at the radius value 1.672: Xbox 1.99; PC 1.30 at scale 0.75, **1.92 at 1.15**, 5.69 at 2.0. The
   best single scale over the radius values of the DLC scenes is 1.06. So 2.0, the default up to 0.1.2, was nearly three
   times too wide. The PC side is an estimate, not a measurement of pictures.

## What the depth of field does in the game, and why it is easy to miss

[offline, except where noted]

- **One setting per level, always on, for the far background.** Nothing near the player is blurred; `dlc_caverns` uses its
  own record 21226 (**in game**: log of `Probe=1`). The composite (palette over the depth, amount, half-resolution blur)
  is the same formula on the Xbox.
- **No cutscene has a focus.** The engine has one (`0x4547d0`, camera key flag bit 6 in the `.mul` streams), but no
  stream switches it on: 0 frames in the 8 DLC cutscenes (DLC1 read from the Xbox originals, DLC2 only from the converted
  files) and in 56 streams of 19 scenes of the PC base game. So its absence is not a conversion fault.

## What the extra does

- **Installer**: sets the three registry values above (records the old ones; removing the extra restores them).
- **`Enabled=1`**: the effect constructor's `fmul qword [0x8430c0]` (0.75) at `0x51755f` reads `RadiusScale` from the
  plugin instead. The resolution term stays; the constant 0.75 itself is not changed (other code may read it).
- **`Cinematic=1`** (enhancement, works without `Enabled`): the frame draw calls the game's own cutscene focus at
  `0x5da13c`, after the scene's settings went to the effects. The plugin makes that call and then, only while a cutscene
  with its own camera plays, writes a focus into the same effect (`TruDoF_cine.h`, `TruDoF_effect.h`):
  - the focus goes to the character (50 bones or more, so no props) that fills the middle of the frame, at the median
    depth of its visible bones; another one takes over within a shot only when it is clearly ahead;
  - the blur grows with the distance from the focus as behind a lens: nothing from 0.8 to 1.25 focus distances, 43 % at
    twice the distance, all of it from 8 times on;
  - full blur in close-ups, slowly less the wider the framing, fading out to the scene's own depth of field;
  - a new focus at every cut, a pull of about 0.45 s within a shot; it stays when the character walks out of the frame.

  The log has a line for every shot (actor, distance, blur). The game's `EnableDepthOfField=0` also switches this off.

| Key | Default | Meaning |
|---|---|---|
| `[DoF] Enabled` | 0 | 1 = use `RadiusScale` (read once at start) |
| `[DoF] RadiusScale` | 1.15 | about as wide as on the Xbox 360; 0.75 = PC as shipped; must be in (0, 4] |
| `[DoF] Cinematic` | 0 | 1 = focus on the character in cutscenes (an addition) |
| `[DoF] CinematicStrength` | 1.0 | how strong that blur is: 1.0 = 1.2 blur levels in a close-up, 2.0 = twice as much |
| `[DoF] Probe` | 0 | 1 = diagnostic log every 5 s, changes nothing on screen |

## Build

    call extras\build_plugin.cmd dof TruDoF

## Checked offline

- `tools/extras_check.py` on the installed test core (stage 52 plus the proposal of #163, `d5546057`): 9/9 sites match, no
  clash with the core patches, TruFlashShadow, TruMotionBlur, TruPhotoMode or TruAchievements. The photo mode writes the same
  effect, but only while it is on, and it refuses to start in a cutscene.
- `extras/maptest.c` (stage 52 image in a suspended process): `Enabled=0` -> operand stays `0x8430c0` (0.75);
  `Enabled=1` -> operand points into the plugin, value as in the ini (0.1: 2.0, and 1.5 with
  `RadiusScale=1.5`); `RadiusScale=9` -> refused, nothing written.
- `test/cine_check.cmd tru.exe` loads the built plugin over the exe's own code and feeds it made-up cutscenes: `PASS`.
  A close-up focuses at 415 for a subject at 400 (the middle of the sharp zone) with 1.20 levels of blur, laid on
  with 109, 198 and 246 of 255 at 2, 3 and 5 focus distances; a medium shot has 0.88 levels, a very wide one none; a prop and a character further back are
  ignored; the focus pull runs over several frames; a cut is taken with and without its mark; nothing is written with
  nobody in the frame, a hidden actor, no cutscene, or `EnableDepthOfField=0`. Negative control: with the camera turned
  away it fails. Which character is picked in the real cutscenes is not covered.
- `xbox_dof_check.py BASE.bin TU.bin` (memory images of the player's own `default.xex`, and of it with
  `default.xexp` applied; file offset = VA - 0x82000000; `tools/ppcdis/ppcdis.c` built as `ppcdis.exe`): `RESULT PASS`,
  exit 0. With `--pair 821c41f0:821c6698:230` (mismatched functions) it fails, exit 1. The TU image used here has the
  image size (0x1280000) and entry point (0x82583178, a function start) of the title-update exe (version 0.0.2.3), as
  read from its XEX header.

## Seen in game

Steam, 2026-12-22, `Cinematic=1`, the DLC1 opening:
- 0.2 (3.0 levels): the focus works, the blur is far too strong.
- 0.2.1 (1.5 levels): better, still a little strong; the change from shot to shot is abrupt and there are only two
  planes, sharp and blurred. Everything behind 1.9 focus distances had the same full blur, and a shot had either all of
  it or none.
- 0.2.2: 1.2 levels, the blur grows with the distance and with the framing. Accepted by the owner as it is, in the opening cutscenes; `Cinematic` stays an option, off by default.

## Still to check in game (0.2.2)

Steam, registry as above:
1. `Enabled=1`: log `on: blur radius scale 1.150 ...`; a DLC scene with a far background, against `Enabled=0`: the
   background is a little softer, nothing near changes.
2. `Cinematic=1`: the close-ups of the DLC1 opening have a soft background and a sharp face; the log names the actor of
   every shot. Look for a wrong character in focus, a jump of the focus within a shot, a sharp edge around hair.
3. Play on after the cutscene: the picture is as with `Cinematic=0`.
