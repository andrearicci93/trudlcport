# Flashlight shadows on PC (TruFlashShadow)

The Xbox 360 version shadows the world from Lara's flashlight. The PC version never did (PCGamingWiki lists it as a
missing 360 feature; no earlier PC fix was found, 2026-11-22). This work makes the PC flashlight cast real-time shadows
with a small ASI plugin. **No game file is changed**; removing the `.asi` restores the stock game.

Status:
- **Latest owner-reported in-game test (Dec 2026):** the Xbox-accurate profile passed on GOG. The owner also compared
  the relevant behavior with the Xbox version. The report below distinguishes those observations from offline code
  findings.
- **Exact GOG install:** gameId `1900745791`, buildId `58082205556264096`; original GOG `tru.exe` MD5
  `76b4da2fd9178299065bb83412f324ef`. The install used Andrea's `v-B270` test prerelease, kit `B270_acqua`
  (`trudlcport-kit-B270.zip`, MD5 `369c35178de78baa5eac46301cd788be`, SHA-256
  `619b7cd0c6a4f8bddbbcd53c429e47e17e2116022d0cdd66ad3656fc337188f0`).
- The tested Xbox-profile ASI was version 0.7.1 (MD5 `0233bf0035169026c04f216148cb7a61`, SHA-256
  `be0d64e095f290a86405f3f064fa6427f563aa8c115537c4a24048e17935d412`). The local install log records the active
  patched `tru.exe` MD5 as `d8067b349c03aeeecb88bce0f60e002c`; that hash is recorded for the install, but has not been
  independently tied to the exact Dec 2026 flashlight play session.
- **Steam: not tested.** The GOG exe is the same retail v1.1 image as the Steamless-unpacked Steam exe at every
  checked site (see the GOG research PR); the plugin checks every byte it patches and patches nothing on a mismatch.
  That offline guard is not a Steam in-game test.
- This contribution updates findings only. It does not submit plugin source or configuration changes.

## The result in one paragraph

The PC game already contains everything the Xbox flashlight shadow needs: the flashlight's shadow-casting spot light
(in `g_personal_light`, DTP 3404, the same data as the Xbox), the spot shadow-map renderer and the material shaders
that sample it. Four run-time gates in the PC code stop it. The plugin opens all four in memory, for the flashlight
only.

## The four gates (PC `tru.exe` addresses)

| # | Gate | Effect | Fix |
|---|---|---|---|
| 1 | Right after the flashlight's chest spot light is created, its cast bit (PCRenderLight `+0xc5` bit 2) is cleared | light never counts as a shadow caster | set the bit again every frame before the shadow pass (hook of the `call RenderShadowMaps 0x5050c0` at `0x509756`) |
| 2 | Each draw passes two lists: all lights and shadow lights (device SetLights `0x5076a0` -> scene `0x505530`); the flashlight is never in the shadow list | its light instance is never registered for the shadow pass (`+0x65` stays 0) | hook the call at `0x5076c2`; pass a copy of the shadow list with the flashlight added (ini `AddToShadowList`, `AddToAllShadowLists` for draws whose light list lacks it) |
| 3 | Static batches (`0x50f7c0`) register as casters (`0x504ee0`) only when their data flag has bit 2 | unflagged level geometry never casts | the three `je` at `0x50fc32 / 0x50fd10 / 0x50fe2f` are removed; a stub at `0x504ee0` sends flagged batches the stock way and unflagged ones to the flashlight only (ini `StaticAllCast`) |
| 4 | Level terrain (`PCRenderTerrain`, vtable slot `0x8499c8` -> draw `0x5128b0`) casts per part through a 128-bit caster mask (part record `+0x18..+0x24`, 0x28-byte records) that never contains the flashlight | poles, beams, steps, platforms never cast | replace the vtable entry with a stub that finds (or appends) the flashlight in the draw's light array and sets its bit in every part mask (ini `TerrainCast`) |

Flashlight identification: a fingerprint of the first 0x40 bytes of its light record (DTP 3407 at `res+0x42c`); the
pointer is checked against the scene light array (`[0xa1407c] + 0xfdfc`, count `+0x14`, array `+0x1c`) before every
use. Every patch site is byte-checked first and refused on mismatch; each part has an ini switch.

The earlier broad profile is not exact Xbox parity: Lara and her gear may still cast, while the Xbox excludes them.
Lara exclusion remains an ongoing bugfix and is not implemented by the tested Xbox-accurate profile.

## How it was found (short)

1. TruMenu `light.list` with the flashlight off / on: one new **point** light; forcing its shadow switch changed
   nothing. The flashlight object `g_personal_light` holds two light records: 3407 = **spot with shadow**, 3408 =
   point. PC and Xbox data are identical; the 5-entry light table puts the spot in entry 3.
2. Overlay experiments on the data produced the first PC flashlight shadows but from the wrong place (entry 5 is the
   bounce light at the beam end); stock data is right, so the blocker is code.
3. A read-only memory monitor (`tools/light_monitor.py`) showed the cast bit is cleared after creation -> gate 1.
   `light.frame` captures showed the light never marked visible -> traced to the SetLights shadow list -> gate 2.
   With these, models cast (Lara, guns, gate bars, vases, medipacks).
4. Ghidra (headless) decompiled the caster paths; plugin diagnostics counted registrations. Side-by-side Xbox clips
   (Xenia) showed what the Xbox shadows. Gate 3 opened static batches; the pole still did not cast; reading the object
   list proved the pole is not an object; RTTI showed the per-part-mask draw `0x5128b0` belongs to `PCRenderTerrain`
   -> gate 4. The 0.5 profile opened all four gates, but its broad caster settings were not yet Xbox-accurate.

## Current findings and status

- **Zone switching:** confirmed stock Xbox behavior, not a PC bug. The profile preserves stock zone and brightness
  behavior rather than forcing shadows into every zone.
- **Hard beam cut:** resolved in the Xbox-accurate GOG test. The broader caster setting forced unmarked batches,
  including water/sea surfaces, to cast into the flashlight shadow. `StaticAllCast=0` stopped that forced casting and
  removed the straight cut; the Xbox reference has no artificial hard cut.
- **High-speed flicker:** present on Xbox too; it is not classified as a PC-only flashlight-shadow defect.
- **Lara/gear shadows:** exclusion remains an ongoing bugfix. The tested profile does not claim exact parity for Lara
  or implement an incomplete exclusion radius.
- The tracked 0.5 source/INI still defaults `StaticAllCast=1`; the owner-tested 0.7.1 profile used `0`. This
  findings-only update does not change the tracked source or configuration.
- Diagnostics were enabled in the earlier 0.5 test INI (`Diagnostics=1`, `LogLevel=1`); they are off by default in
  the owner-tested Xbox-accurate profile.
- **Underwater:** no flashlight shadows underwater on PC with the plugin. Xbox comparison still to do (it may be the
  same zone behaviour, or a separate underwater render path).
- Mounting the motorcycle turns the flashlight off at once (game behaviour), so the plugin is not active while riding.
- Also seen working in an ultrawide test build (a separate aspect-ratio plugin loaded at the same time): no conflict
  noticed.

## Planned (not in the original plugin PR)

- **Fifth gate:** keep the flashlight shadow on in every lighting zone, so the pillar-room pillars and the sea levels
  get shadows too (beyond the Xbox).
- **Menu / launcher option** to turn the flashlight shadows on and off, next to the game's own shadow settings.
- **Motorcycle headlight shadows:** the headlight's spot record has shadow byte 0 on PC and on Xbox; the same four
  gates could be reused (beyond the Xbox).
- Regression pass (combat, cutscenes, DLC 2, saves) and release defaults before the original PR leaves draft.

The Lara / gear exclusion bugfix remains ongoing. Steam remains untested.

## Files

- `src/TruFlashShadow.cpp`, `src/TruFlashShadow.ini`, `src/build.bat` (MSVC Build Tools, x86, `/MT`).
- `tools/light_monitor.py`: read-only monitor of the scene lights in a running `tru.exe`.

Install: put `TruFlashShadow.asi` + `.ini` next to `tru.exe` (loaded by the ASI loader that the DLC kit already uses).
It writes `TruFlashShadow.log` next to the game.

## Contributors

Investigation and code by the GOG tester and Claude Code (Anthropic), November 2026.
