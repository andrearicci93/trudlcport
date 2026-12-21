# TruMotionBlur (parity extra, off by default)

The Xbox 360 version draws Lara, enemies, weapons and a few gadgets with per-object motion blur; the PC version has the
flag and the setters but not the render pass. This plugin brings the pass back. Findings: `docs/ENGINE.md` 17.5; open
points: `docs/INVESTIGATION.md` 21; shaders: `tools/motion_blur_shaders.py` (our own assembly, proven equal to the
Xbox shaders offline; `TruMotionBlurShaders.h` is generated from it).

## State

**0.2 draws the blur on rigid objects only**: flagged objects whose model is not skinned (weapons, PDA / binoculars /
flashlight, motorcycle). Lara, enemies, the doppelganger and the thralls are skinned: 0.2 counts them (`skinned` in the
log) and leaves them as they are.

How it works (details in the source header and `docs/ENGINE.md` 17.5):

1. The PC passes the Xbox gate to `SetMotionBlur` (object flag bit 7, script switch, no active sequence).
2. After the engine draws a flagged rigid batch in the opaque pass (0x200) of the main scene, the plugin records that
   draw from the engine's own objects (vertex declaration, streams, index buffer, draw arguments) with its World and
   ViewProject matrices.
3. Where the Xbox draws its pass 0x10 (right before scene list 0x400) the plugin copies the colour target, copies the
   INTZ depth into an R32F texture and draws the recorded batches again with the motion-blur shaders: vertices on the
   trailing side are pulled back to where the object was one frame ago, and the pixel shader averages 16 taps along the
   motion, skipping taps hidden behind nearer geometry. A D3D state block restores every device state afterwards.

The trail covers the motion of one frame, at most 1/30 s (`MotionBlurStrength = min(1, 1 / (30 dt))` as on the
Xbox): strength 1 at 30 fps and above. At 60 fps one frame is 1/60 s, so the trail is half as long in time as on the
Xbox at 30 fps; `StrengthScale=2` stretches it to 1/30 s (the strength is capped at 2).

## Install (test machine)

1. Build: `build.bat` (MSVC Build Tools, x86) -> `build\extras\motionblur\TruMotionBlur.asi` and `.ini`.
2. Copy `TruMotionBlur.asi` and `TruMotionBlur.ini` next to `tru.exe` (the ASI loader of ModLoader loads it).
3. In the ini: `Enabled=1` (the pass is on with `Render=1`, the default). `Probe=1` adds the 0.1 probe lines.
4. Remove both files to uninstall.

## In-game test of 0.2

Play a few minutes with a weapon drawn, ideally:

- Lara running and jumping with pistols out, then aiming and turning the camera fast (weapons in her hands);
- a scene with the motorcycle (if reachable), or the PDA / binoculars;
- a fight, and a cutscene (the Xbox gate switches the blur off while a sequence object is active).

What to look for on screen: a short smear behind the **weapons** (and gadgets / motorcycle) when they move fast across
the screen, in the direction they came from; nothing when they stand still; no smear on Lara's body (skinned, not in
0.2); no flicker, black or coloured blocks, holes in the scene, or changes elsewhere in the picture. A quick A/B:
`Render=0` in the ini must give the old picture.

What to send: `TruMotionBlur.log`. The lines to look at:

| Line | Expected |
|---|---|
| `TruMotionBlur 0.2 ...` then `patched 7 sites (14 render guards checked); pass armed` | the pass is armed (8 with `Probe=1`). `pass off` + a `render guard ... differs` line = the exe is not the one the sites were taken from |
| `T3 formats at list 0x400: depth-stencil fmt 1515474505 (INTZ = 1515474505) ...` | the depth the blur samples is INTZ (as seen with 0.1) |
| `R resources: colour copy WxH format 21, depth copy R32F yes` | the copies exist (once per resolution or device reset) |
| `R 600 frames: rigid batches captured N, drawn N, frames with the pass F (depth test F), first sight ...; skipped: skinned S, other scenes O, vertex format V, overflow 0; last strength s, frame time t` | N > 0 while a weapon is drawn, `drawn` = `captured`, `depth test` = `frames with the pass`, `skinned` > 0 (Lara), `last strength` 1.000 at 30 fps and above |
| `R vertex format ...: position type 2, normal type 6 -> replayed` / `skipped` | only with `Probe=1` or when a format is skipped: the formats the rigid batches use |
| `R error: ...` or `R capture faulted` / `R replay faulted` | must not appear; if one does, the pass switched itself off: send the log |

Sites (all compared with the expected bytes before any write; on a mismatch nothing is patched) and the render guards
(code whose fields the capture reads; on a mismatch the pass stays off): see `../extra.json`.

## Offline checks

    python -I tools/motion_blur_shaders.py proof --xbox <Xbox TU image>          shaders: model, Xbox oracle, mutants
    python -I tools/motion_blur_shaders.py check-header extras/motionblur/src/TruMotionBlurShaders.h
    python -I tools/extras_check.py --extras <folder with motionblur> <exe>       sites and guards on an exe
    extras\motionblur\test\build_test.bat, then (from the repository root)
    build\extras\motionblur\test\mb_offline_test.exe install <exe> build\extras\motionblur\TruMotionBlur.asi [core|guard]
    build\extras\motionblur\test\mb_offline_test.exe d3d

`install` maps the exe into a suspended child process at its image base, loads the plugin there and checks the patched
sites, the refusal on a changed core byte (`core`) or render guard (`guard`), and two hooks run through their
trampolines. `d3d` creates a pure HAL device as the engine does and checks the state block, the shaders, the INTZ
depth copy and the blur draw (no motion = the scene copy pixel for pixel; motion changes pixels).

## Skinned objects (next)

Most flagged objects are skinned and their palettes are large: the 0.1 probe saw up to 42 bones per batch and 4000 of
9600 flagged batches above 40 bones (in game, 2026-12-18). The skinned VS needs the current and the previous palette
(3 rows each), 6 registers per bone, which leaves room for 40 bones next to the 11 other registers (`vs_mb_w4`, proven
and accepted by the D3D9 runtime) - not enough for every batch. Plan: batches up to 40 bones use that constant layout;
larger ones keep the current rows in constants and read the previous rows from a float texture (A32B32G32R32F, 3 texels
per bone) with `texldl` in the VS (vertex texture fetch; the Xbox VS fetches its palette too), which needs a capability
check at start and a proof of its own. The palette of a batch is the one the engine uploads (`0x50f0e0`, VS c85,
cached per batch: the plugin has to keep the last upload, not only watch it); the previous palette is kept per object
and batch the same way 0.2 keeps the previous World.
