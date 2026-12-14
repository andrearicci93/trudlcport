# TruMotionBlur (parity extra, off by default)

The Xbox 360 version draws Lara, enemies, weapons and a few gadgets with per-object motion blur; the PC version has the
flag and the setters but not the render pass. This plugin brings the pass back. Findings: `docs/ENGINE.md` 17.5; open
points: `docs/INVESTIGATION.md` 20; shaders: `tools/motion_blur_shaders.py` (our own assembly, proven equal to the
Xbox shaders offline).

## State

**0.1 is a probe**: it changes nothing on screen and only writes `TruMotionBlur.log`. It answers the in-game questions
the pass depends on:

| Test | What the log shows |
|---|---|
| T0 | `T0 script switch ... -> n`: a level script set the motion-blur switch (byte `0x8aa838`) |
| T1 | per summary line: instance draws, objects with the Xbox flag, gate results; with `ApplyFlag=1` also the flagged model batches and their largest skin palette (`max bones`, must stay <= 40) |
| T3 | once `T3 formats`: depth-stencil and render-target formats, INTZ support; per summary line: frames with the engine `DepthBuffer` / `BackBuffer` texture and with water |

## Install (test machine)

1. Build: `build.bat` (MSVC Build Tools, x86).
2. Copy `TruMotionBlur.asi` and `TruMotionBlur.ini` next to `tru.exe` (the ASI loader of ModLoader loads it).
3. In the ini: `Enabled=1`; for T1 with batches also `ApplyFlag=1`.
4. Play: a cutscene, a fight, Lara running and jumping, a room with water, a room without water.
5. Send `TruMotionBlur.log`. Remove both files to uninstall.

Sites (all compared with the expected bytes before any write; on a mismatch nothing is patched): see `../extra.json`.
