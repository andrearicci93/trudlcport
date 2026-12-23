# TruMotionBlur (parity extra, off by default)

The Xbox 360 version draws Lara, enemies, weapons and a few gadgets with per-object motion blur; the PC version has the
flag and the setters but not the render pass. This plugin brings the pass back. Findings: `docs/ENGINE.md` 17.5; open
points: `docs/INVESTIGATION.md` 21; shaders: `tools/motion_blur_shaders.py` (our own assembly, proven equal to the
Xbox shaders offline; `TruMotionBlurShaders.h` is generated from it).

## State

**0.3 draws the blur on every flagged object**: Lara, enemies, the doppelganger, thralls, weapons and gadgets. 0.2 only
handled rigid models and therefore drew nothing: in the game every flagged object, weapons included, is skinned (in game,
2026-12-21: 0 rigid batches, 3.3 million skinned ones skipped). 0.3 has passed the offline checks below; it has not run in
the game yet.

How it works (details in the source header and `docs/ENGINE.md` 17.5):

1. The PC passes the Xbox gate to `SetMotionBlur` (object flag bit 7, script switch, no active sequence).
2. After the engine draws a flagged batch in the opaque pass (0x200) of the main scene, the plugin records that draw from
   the engine's own objects (vertex declaration, streams, index buffer, draw arguments, bone matrices, camera).
3. Where the Xbox draws its pass 0x10 (right before scene list 0x400) the plugin copies the colour target, copies the
   INTZ depth into an R32F texture and draws the recorded batches again with the motion-blur shaders: vertices on the
   trailing side are pulled back to where the object was, and the pixel shader averages 16 taps along the motion, skipping
   taps hidden behind nearer geometry. A D3D state block restores every device state afterwards.

Current and previous bone matrices of a 42-bone batch do not fit into the 256 vertex shader constants together, so the
previous ones come from a float vertex texture (one row per batch; the Xbox shader fetches its palette as well). The pass
switches itself off, with a log line, if the graphics driver has no float vertex textures.

**Length of the trail.** The Xbox runs at 30 fps and blurs over one frame, at most 1/30 s. One frame at 160 fps is only
1/160 s, so 0.3 keeps the matrices of the last frames and blurs over 1/30 s at every frame rate (`StrengthScale=1.0`;
2.0 = 1/15 s). A camera cut, a teleport or a frame without the object starts a new history, so nothing smears across a cut.

## Install (test machine)

1. Build: `build.bat` (MSVC Build Tools, x86) -> `build\extras\motionblur\TruMotionBlur.asi` and `.ini`.
2. Copy `TruMotionBlur.asi` and `TruMotionBlur.ini` next to `tru.exe` (the ASI loader of ModLoader loads it).
3. In the ini: `Enabled=1` (the pass is on with `Render=1`, the default). `Probe=1` adds the 0.1 probe lines.
4. Remove both files to uninstall.

## In-game test of 0.3

1. `Show=1` in the ini first: every flagged object is painted (blue = drawn by the pass, red / green = sideways / up-down
   motion). Lara must be coloured over her whole body. The rest of the picture must be unchanged.
2. `Show=0`: run, jump, roll, fight, turn the camera fast. Arms, legs and weapons leave a soft trail in the direction they
   came from; standing still changes nothing. No flicker, blocks, holes, or trails across the screen after a camera cut.
3. `StrengthScale=2.0` and `Render=0` for comparison. These three settings are read again every few seconds: edit and save
   the ini while the game runs.

What to send: `TruMotionBlur.log`. The lines to look at:

| Line | Expected |
|---|---|
| `TruMotionBlur 0.3 ...` then `patched 7 sites (18 render guards checked); pass armed` | the pass is armed (8 sites with `Probe=1`). `pass off` + a `render guard ... differs` line = the exe is not the one the sites were taken from |
| `R vertex format ...: position type 2, normal 7, weights 8, indices 8 -> skinned` | one line per vertex format; `skipped (normal type)` = a format the blur does not know |
| `R resources: colour copy WxH format 21, depth copy R32F yes` | the copies exist (once per resolution or device reset) |
| `R 600 frames: batches captured N (skinned N), drawn M, frames with the pass F (depth test F), no history yet h, cuts c; skipped: ...; longest trail P px, last strength s from A ms ago, ...` | N and M > 0 and close to each other (M + h = N), `untagged` near 0, `overflow` 0, A about 33 ms |
| `R error: ...`, `R capture faulted`, `R replay faulted` | must not appear; if one does, the pass switched itself off: send the log |

Sites (all compared with the expected bytes before any write; on a mismatch nothing is patched) and the render guards
(code whose fields the capture reads; on a mismatch the pass stays off): see `../extra.json`.

## Offline checks

    python -I tools/motion_blur_shaders.py proof --xbox <Xbox TU image>          shaders: model, Xbox oracle, mutants
    python -I tools/motion_blur_shaders.py check-header extras/motionblur/src/TruMotionBlurShaders.h
    python -I tools/extras_check.py --extras <folder with motionblur> <exe>       sites and guards on an exe
    extras\motionblur\test\build_test.bat, then (from the repository root)
    build\extras\motionblur\test\mb_offline_test.exe install <exe> build\extras\motionblur\TruMotionBlur.asi [core|guard]
    build\extras\motionblur\test\mb_offline_test.exe engine <exe>
    build\extras\motionblur\test\mb_offline_test.exe d3d

`install` maps the exe into a suspended child process at its image base, loads the plugin there and checks the patched
sites, the refusal on a changed core byte (`core`) or render guard (`guard`), and two hooks run through their
trampolines. `d3d` creates a pure HAL device as the engine does and checks the state block, the shaders, the INTZ
depth copy and the blur draw (no motion = the scene copy pixel for pixel; motion changes pixels).

`engine` maps the exe the same way and runs the plugin's own capture, history and replay on fake engine objects with a real
device: the engine's extras-block code (`0x4f55b0`) moves the block every frame and the plugin's tag survives; the engine's
palette code (`0x50f0e0`) and the plugin build the same 42-bone palette; the trail has the same length from 20 to 400 fps;
a 42-bone box drawn with the engine's skinning arithmetic is covered on every pixel (same depth), stands still without a
changed pixel, leaves the same picture at 30 and 150 fps, and the skinned picture equals the rigid one. With the
environment variable `MB_TEST_OUT` set to a folder the pictures are saved there.
