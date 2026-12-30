# Stage 65 `shadowcam`: the camera when she aims with the shadow power (B367, number provisional)

Input stage 64 `shadowshot` `e711d27e`, output `96c66d2cae9450538407da10d0eacbe8`. 23 bytes change.

## Fault

Lara's Shadow: when the doppelganger aims with the shadow power, the camera stays far away. In the Xbox version it goes close to
her.

The camera manager (`0x5e7fe0`) picks one of four modes while the combat camera runs: 0x33 (a grapple), 0x34 (slow motion), 0x30
(locked on a target) or 1. PC and retail Xbox (PC `0x5e80a9`) take Lara's adrenaline for slow motion (Lara +0x1fc bit 27), the title
update (`0x822acdd0`) takes the shadow power when the doppelganger is played. She has no adrenaline, so the PC never chose 0x34.

## Change

| Address | Before | After |
|---|---|---|
| `0x5e80a9` (11 bytes) | `mov eax, [ecx+0x1fc]; mov ecx, eax; shr ecx, 0x1b` | `call 0x1244580`; 6 x `nop` |
| `0x1244580` (15 bytes, `.tuclb`) | free | eax = Lara's flags as before, ecx = the predicate `0x765600` "slow motion runs" (1047) |

Without the doppelganger the predicate reads the same bit of Lara as before: base game and DLC 1 get the old answer. No mask bit.

## Gates

- `check_shadowcam.py IN64.exe NEW.exe NEW.json`: 34 / 34.
- `emu_shadowcam.py IN64.exe NEW.exe`: 5 / 5, 4156 cases against both rules.

## Tested in game

2026-12-30, LukasKurthRocks: Steam Machine, Proton, this exe, and the Xbox version with the title update in Xenia.

| | Xbox | this stage | stage 62 |
|---|---|---|---|
| Aiming with the shadow power | mode 0x34, close to her | 0x34, close to her | 0x01, far away |
| Shadow strike X (hold LB, then X) | 0x3b, 0x22, camera swings behind her | the same | the same |
| Shadow strike Y (hold LB, then Y) | 0x20, camera swings behind her | the same | the same |

The stage was written for a report that the camera swings behind her at punch and kick. The Xbox version does that too, so it is
no fault, and this stage does not change it.

Not tested: Windows.
