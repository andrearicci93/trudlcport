# Stage 63 `veinreach`: she reaches out for a rock vein (B365, number provisional)

Input stage 62 `notify` `074981bd`, output `71ec42c5bb51b752e9beb8f283b796eb`. 41 bytes change.

## Fault

Lara's Shadow: in a jump to a rock vein the doppelganger flies feet first, with bent knees, until she sticks to the vein. With the
title update's rule she stretches her arms up and reaches for it.

| Step | Where | What happens |
|---|---|---|
| 1 | state 0x137 of her chart (`doppelganger_casual.drm`, DTP 20212) | starts the in-air animation script, DTP 22428 |
| 2 | the script | asks script function 0x31: is there something to hold on to? Yes: node 0x47a `inair_hand_*`. No: node 0x47d `NG_InAir_Feet_Forward_*` |
| 3 | PC `0x6e9e00` = retail `0x823ee1e0` | yes when bit 22 of the jump target's flags (game +0xa6c) is set. A vein does not have it |
| 4 | title update `0x823f08c8` | yes also when the jump target (game +0xa64) is a markup of type 22, a rock vein |

Of the 102 script functions (table `0x8abf90`) this is the only one the title update changed.

## Change

| Address | Before | After |
|---|---|---|
| `0x6e9e05` (6 bytes) | `mov ecx, [eax+0xa6c]` | `jmp 0x1244550; nop` |
| `0x1244550` (46 bytes, `.tuclb`) | free | the title update's rule, then back to `0x6e9e0e` / `0x6e9e14` |

Markups of type 22 exist only in DLC 2, so the base game and DLC 1 get the old answer. No mask bit.

## Gates

- `check_veinreach.py IN62.exe NEW.exe NEW.json`: 33 / 33.
- `emu_veinreach.py IN62.exe NEW.exe`: 3 / 3, 17990 cases against the rules of the retail game and of the title update.
- `emu_veinreach.py ... --script doppelganger_casual.drm` (your own converted file) also runs the animation script itself.

## Tested in game

2026-12-30, LukasKurthRocks, Steam Machine, Proton, in the exe `96c66d2c` (this stage with the stages 64 and 65). Jump from ledge
2527 to vein 2569 in `dlc2_goo_room`, shadow power on. With stage 62 she flies feet first, with this stage she reaches for the vein.
The game has the vein as its target in both. Start at the right end of the ledge (x 22960): from the middle she arrives too low,
there is no target, and both look the same.

Not tested: other veins, Windows.
