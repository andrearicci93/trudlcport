# Stage 45 `k2` - the rock-vein drop of stage 7 at the title update's value

Exe chain stage 45 on stage 44 `melee` (input `d951522c2358853f300a326026db6c97`, output
`9b92cf01635594c5a9c91c39fd57b61b`). Checked offline (static and unicorn gates); **not tested in game yet**. Number and
input md5 to be agreed: they follow the final merge order (the script asserts its input md5; renumbering = a new
`IN_MD5`, a new row in `chain.py` and a new run).

## What is wrong in stage 7

Stage 7 (`s7`, part S7d) gives the TNode attach point of a type-22 markup box (the DLC 2 rock vein) the title update's
branch: the default of `PLAYER_GetMarkupAttachTNodeAttachmentPoint` (PC 0x707c60, site 0x707fc8) jumps to the cave
0x123f5cb in `.tuext`, which computes `position + normalize(facing) x K1`, then `z - K2` (TU 0x823fdd9c..0x823fde10).

| constant | address | stage 7 value | TU value | TU load |
|---|---|---|---|---|
| K1 | 0x123d9b0 | 0x423da148 = 47.4075 | the same (TU 0x82051bc0) | right |
| K2 | 0x123d9b4 | 0x40018d08 = **2.024233** | 0x43ed099a = **474.075** | 0x823fddc4 `lis r9, -0x7df8` (r9 = 0x82080000), 0x823fddc8 `lfs f0, -0x1a54(r9)` -> **0x8207e5ac** |

The displacement of `lfs` is signed: 0x82080000 - 0x1a54 = 0x8207e5ac. Reading 0xe5ac as unsigned gives 0x8208e5ac, the
address the stage 7 source names; the word there (2.024233) belongs to a table of {function pointer, float} pairs. Of the 33
float constants the code in the four added sections reads, this is the only one 0x10000 away from a loaded TU address. The PC exe
holds 474.075 itself at 0x85e640 (three readers in the base game). Effect: the type-22 attach point sits **472.05 units
higher** than in the title update (worked example below).

## The stage

- One site, data only: 0x123d9b4 (file 0x6279b4) `08 8d 01 40` -> `9a 09 ed 43`.
- The script asserts the S7d jump 0x707fc8 -> 0x123f5cb, the cave bytes around both constants, that the address
  0x123d9b4 occurs exactly once in the image (the operand of `subss xmm2, [0x123d9b4]` at 0x123f62d) and that nothing
  else changes.
- No mask bit: there is one correct value; the old one is an address slip, not a behaviour to switch to.
- Alternative: fix the constant in the stage 7 source itself. That changes the md5 of stage 7 and of every later
  stage (each asserts its input md5), so the whole chain would get new numbers; this stage leaves them as they are and
  can be dropped once stage 7 carries the right value.

## Gates

| gate | result |
|---|---|
| `patch_k2.py 44 45` twice | `9b92cf01635594c5a9c91c39fd57b61b` both times; run on its own output: refused (input md5) |
| `check_k2.py 44 45` (capstone) | 12 / 12: only the 4 bytes of K2 changed, new word = TU 474.075 = PC 0x85e640, K1 unchanged, the cave decodes the same on both exes, K2 read once (0x123f62d), the address nowhere else, S7d jump unchanged, `.tucmb` byte-equal |
| `emu_k2.py 44 45` (unicorn) | 35 / 35: the cave with type-22 boxes on both exes = float32 model with K2 2.024233 (44) / 474.075 (45), x / y / w unchanged, z 472.05 lower, the TU formula within 0.001; worked example position (1000, 2000, 3000), facing (0, -3, 0): z 2525.925 (45, = TU) / 2997.976 (44); types 21 / 23 / no markup: the PC copy path on both |
| `emu_melee.py 43 45` | 71 / 71 (stage 44 unchanged on 45) |
| `exe_patches.py check 45` | profile `b303`, no unknown entry; 44 = `b302` |

## Test in game (not run)

DLC 2, goo room (`dlc2_goo_room`), shadow power on, jump with LB / RB + A from the upper edge onto the rock vein: Lara
hangs by her hands with her body below the vein (TU), not with her body level with it.
