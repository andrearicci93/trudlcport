# Enemy approach speed above 30 fps (MeleeAttack, `0x647080`)

Category: `[port]`. Findings note for the exe side: addresses, original and new bytes, rationale and check scripts.
No exe or game data is in this folder.

**Exe chain stage 56 `approach`** (B331, number provisional): `patch_approach.py` on stage 55 `releasewalk`, output
`b1b592f5603fd872095443edb3bd6e66`. Gates: `check_approach.py` 9 / 9, `emu_approach.py` 15 / 15. Each of the two bytes alone and
the unchanged exe fail both gates.

## Symptom
In DLC 2 fights the yeti thralls seem to teleport when they pounce. The higher the frame rate, the faster the jump.

## Cause (offline, from the code)
The MeleeAttack update (`0x665f10`, its only direct call of the approach at `0x6661b6`) moves the enemy with
`0x647080(inst, target, step, stop)`. `step` is the melee record `+0x1e4` (94.82 for the yeti pounce).
The limit is applied per frame. The title update's twin `0x8230f3c8` applies it per 1/30 s: it multiplies the step by
t, the enemy frame time in 1/30 s (`fmuls` at `0x8230f46c`). The PC function does not multiply, so the move is longer
the faster the frame rate.

## Fix: two bytes (exe, PC 1.1)
| VA | File offset | Original | New | Meaning |
|---|---|---|---|---|
| `0x647157` | `0x247157` | `d9` | `da` | `fstp st(1)` -> `fstp st(2)`: drops g, keeps v |
| `0x64715e` | `0x24715e` | `f1` | `f9` | `fdivrp` -> `fdivp`: the order for the new stack |

The scale becomes step / v = step * t / g, so one limited move is `step * t` long. The stack depth and the code size
do not change, and no code cave or mask bit is needed. Both bytes must change together.

**Deliberate difference from the title update.** The title update compares v with t * step; the fix compares v with
step, as the PC does already. For t < 1 the title-update form can make a last move of step * t although less is left,
and pass the stop point. The fix does not. At t = 1 they agree. Above 30 fps (t < 1) the form in the title update is
the one that can overshoot.

## Evidence
| Claim | Level | How |
|---|---|---|
| The pounce moves a fixed ~94.8 units per frame, before the fix | in game | read-only recording: 81 single steps, 90.56 to 95.49, median 94.82 (owner, GOG). The frame rate was **not** locked: in the fight recording the frame time varies from about 68 to 76 fps, with dips to 30 fps (frame time 33.3 ms) that follow a large step. The 11.9 ms end of the earlier range is not traced to a file yet |
| Overshoot at a locked frame rate (the owner's report: fps locked, overshoot after the afterburner starts) | hypothesis | the recording shows variation, not a lock; the lock must be confirmed with a run that logs `ft` on every row |
| At 60 fps the fix halves the move: before 5 689 u/s, corrected 2 845 u/s | offline; in game (2026-12-24, Steam Machine, 60 fps, bytes in memory) | `emu_approach.py`; position read from memory during one long pounce on each side: 3889 units in 0.69 s = about 5660 u/s without the bytes, about 2900 u/s with them. The yeti still attacks |
| The PC function ignores the frame time in the limited move | offline | disassembly above; `steptest.cpp` runs the game's own bytes |
| The title update multiplies by the frame time | offline | title-update code above; words checked by `check_enemy_approach.py` |
| Corrected speed 2 845 u/s at 30 to 165 fps (before: 6 827 at 72 fps, 13 654 at 144) | offline | `check_enemy_approach.py` (arithmetic); `steptest.cpp` |
| Nothing changes at exactly 30 fps | offline | `steptest.cpp`: 200 000 of 200 000 random cases bit-identical |
| No moves past the stop point | offline | `steptest.cpp`: 1 673 -> 0 of 200 000 random cases; `check_enemy_approach.py`: 0 of 200 000 |
| The teleport is gone with the two bytes applied in memory | in game (player report, 2026-12-16) | the same two bytes written into the running game by a plugin; the owner reports the teleport gone. **No recording was made after the fix and the frame rate was not noted.** Not a result of the exe build |

## Not checked (say so before any claim)
- The stage 56 exe itself is not played; the measurement at 60 fps used the bytes in memory. Where exactly the yeti stops was
  not measured.
- The GOG exe MD5 in the notes from the test folder (`d8067b34…`, "already unpacked") differs from the GOG MD5 in the README
  (`76b4da2f…`). Which exe was used for the in-game test is to be confirmed.
- Normal yeti, knight and viking thralls on purpose; base-game and DLC 1 enemies. The function is shared, so every enemy
  with a step in its record is affected.
- Retail Xbox code (before the title update) was not looked at. The title update is not claimed to have introduced this.
- Left as it is: the enemy clock (`0x6714a0`) refreshes only from 0.1 of a 1/30 s frame. In very slow motion (world
  scale 0.10 at 72 fps) the approach is still about 2.5 times too fast; before the fix about 24 times.

## Check it
    python -I check_enemy_approach.py TRU_EXE [TU_IMAGE]
Expected: `RESULT all passed`, exit 0. Without TU_IMAGE the Xbox words are skipped. Before applying, the site must say
"original". The script reads the exe and changes nothing.

Native test (32-bit Visual Studio prompt), runs the real function outside the game:

    cl /nologo /O1 /EHsc /fp:precise /std:c++17 /Fe:steptest.exe steptest.cpp /link /BASE:0x20000000 /FIXED
    steptest.exe TRU_EXE

It needs an exe with the original bytes and stops with "bytes differ" otherwise.

## Status of the upstream work
- Offline arithmetic check run: `python -I work/ws/stage_approach/check_enemy_approach.py` without an exe: all checks pass.
- Catalogue entry `ours.approach`. `check_enemy_approach.py` passes on the Steamless output, the stage 52 and the stage 56 exe.
- No overlap with the sites of existing patches (`ours.melee` at `0x65c9ea`, `0x66672c`, `0x666740`, `0x859160`, and the
  others in `docs/data/exe_patches.json`).
- PR #81 (MeleeAttack, stage 45) changes the same enemy state; it has not been read line by line here.
