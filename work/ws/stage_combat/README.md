# B294 / exe stage 38 `combat`: chunkdoll limit 4 -> 8 as the TU, in an own section `.tucmb`

Input stage 37 `tu77bd80` (the B289 kit exe) md5 `746e02d9da5cb2237d45f9ce26681fbd`.
Output `tru_s8n_sap_cs2_tu616_hud_combat_cs.exe` md5 **`85e9e2cce9f189462c3549a4728f26ed`** (catalogue entry `ours.combat`,
profile `b294`). The stage code is checked **offline** (code reading, byte comparison, a static walk of the decoded code).
In game: the limit 8 / 4 at the same compare in the fork's exe, and the B294 exe started (see `docs/INVESTIGATION.md` 14);
a fight on the B294 exe with the mask A / B is still open.

| File | What |
|---|---|
| `patch_combat.py` | stage 38 script: `patch_combat.py IN.exe OUT.exe`; asserts the input md5, the fin mask (0x3f + `FIN1`), records 1008 / 1015 retail and the compare context; adds `.tucmb`, writes the hook; `.tufin` / `.tuext` byte-equal before and after; writes `OUT.json` (sites, labels) next to the output |
| `check_combat.py` | read-only static gate (capstone only, no emulator): `check_combat.py B289.exe NEW.exe`; reads `NEW.json`; exit 0 = 19 / 19 PASS (`run_gates.py` GATES entry `combat`) |
| `patch_state1004.py`, `check_state1004.py`, `emu_state1004.py` | stage 40 `state1004` (bit 6 of the same mask): `README_state1004.md` |
| `patch_combat2.py`, `check_combat2.py`, `emu_combat2.py` | stage 41 `combat2` on stage 40 (bits 3 / 4 / 5 of the same mask): `README_combat2.md` |
| `patch_difmedium.py`, `check_difmedium.py`, `emu_difmedium.py` | stage 42 `difmedium` on stage 41 (bit 7 of the same mask): tailoring reset to Medium in the dialog accept case 8, `README_difmedium.md` |
| `patch_death.py`, `check_death.py`, `emu_death.py` | stage 44 `death` on stage 43 `k2fix` (bits 8..13 of the same mask): the TU's death chain of the DLC 2 thralls (notifications 33 / 34 / 38, regeneration list, Land, T5), `README_death.md` |
| `patch_melee.py`, `check_melee.py`, `emu_melee.py` | stage 45 `melee` on stage 44 (bits 14 / 15 of the same mask): the TU's three changes to the enemy state MeleeAttack (T-M1 / T-M2 / T-M3), `README_melee.md` |
| `patch_hit.py`, `check_hit.py`, `emu_hit.py` | stage 48 `hit` on stage 47 `padshadow` (bits 16 / 17 / 18 of the same mask): the TU's hit structures (K-1) and knockback force from the companion hit records, `README_hit.md` |
| `patch_mission.py`, `check_mission.py`, `emu_mission.py` | stage 49 `mission` on stage 48 (bits 19 / 20 of the same mask): the rest of the TU's dialog accept case 8 (DLC 2 from the game without the outfit selection, new-game block, render-hold clear), `README_mission.md` |

Requirements: `capstone` (`requirements.txt`). Commands (repository root):
`python -I -B work/ws/stage_combat/patch_combat.py IN.exe OUT.exe`, `python -I -B work/ws/stage_combat/check_combat.py IN.exe OUT.exe`;
in the chain: `work/ws/exe_chain/tools/chain.py` stage 38 `combat`, `run_gates.py` GATES `combat`.

## 1. What it fixes

"Create chunkdoll" `0x696f90` (a beaten thrall shatters into a chunkdoll: 8 / 13 / 14 piece bodies, 7.5 s) refuses while the
global count `[0xecfc70]` is at the limit:

| Image | Compare | Limit |
|---|---|---|
| PC 1.1 | `0x696fa8` `cmp dword ptr [0xecfc70], 4` (`83 3d 70 fc ec 00 04`), then `jl 0x696fc5` | 4 |
| Xbox retail | `0x823769a0` | 4 |
| Xbox TU | `0x823766c0`, `0x82376700` `cmpwi r11, 8` | 8 |

The count is only incremented (`0x6970b8`) and decremented (`0x696e5c`); no array or pool is sized by it, so the limit 8 needs
no other change. 8 x 14 = 112 piece bodies of the 405 in the physics pool at most. With `up.chunk` (stage 32) the lock guard
at `0x697067` runs after the limit, for every chunkdoll.

## 2. Section `.tucmb` and the mask

| Header field | B289 | B294 |
|---|---|---|
| NumberOfSections (0x400106) | 10 | 11 |
| SizeOfImage (0x400151) | 0xE43000 | 0xE44000 |
| section 11 (header 0x400388) | - | `.tucmb` VA 0x1243000, 0x1000, raw 0x62d000 (end of file), RWX `0xe0000060` |

| `.tucmb` offset | Use |
|---|---|
| 0x000 | mask dword (file offset 0x62d000), **default 0x04** |
| 0x004 | marker `CMB1` |
| 0x008..0x1ff | free data for later combat parts |
| 0x200..0x220 | limit code (33 B) |
| 0x221..0xfff | free code (3551 B) |

Mask bits: bit 0 / bit 1 reserved (clear; a first draft held states 1008 / 1015 there, kept free so bit 2 keeps its number),
**bit 2 = chunkdoll limit 8**, bits 3..31 free (next combat part = next bit). Mask 0 = B289 on every path; the mask can be
changed at run time (the section is writable).

## 3. Sites (VA, old, new)

| VA (file offset) | Old | New | What |
|---|---|---|---|
| 0x400106 (0x106), 1 B | `0a` | `0b` | NumberOfSections (also an `up.sections` site: `takes_over`) |
| 0x400151 (0x151), 2 B | `30e4` | `40e4` | SizeOfImage (also an `up.sections` site: `takes_over`) |
| 0x400388 (0x388), 40 B | zeros | `.tucmb` section header | section 11 |
| 0x696fa8 (0x296fa8), 7 B | `833d70fcec0004` | `e953c2ba00cccc` | `jmp 0x1243200` + 2 x `int3` |
| 0x1243000 (0x62d000), 4096 B | - | md5 `2cd322d98cf927ee092eae69db32a225` | mask 0x04, `CMB1`, code at 0x1243200 |

Code at 0x1243200: `test byte ptr [0x1243000], 4; je +; cmp dword ptr [0xecfc70], 8; jmp 0x696faf; +: cmp dword ptr
[0xecfc70], 4; jmp 0x696faf`. The kept `jl` at 0x696faf decides; eax (the object id used at 0x696fc7) is not written.
No other byte differs (`exe_patches.py diff` B289 -> B294: 6 ranges, all catalogued).

Nothing in `.tufin` (fin mask 0x1242020 stays 0x3f) and nothing in `.tuext` (records 1008 / 1015 stay retail): upstream PR #64
(`fin1008`, finisher Y) follows as stage 39 on this output with only a new input md5 (offline: `58129c149895a20e09cd371d8cdb1b1e`,
the same file as this stage applied on top of #64's output; its emulator gate needs the image mapped up to 0x1244000).

## 4. Checks, what is proven and what is not

- `check_combat.py B289.exe B294.exe`: **19 / 19 PASS** (G1 input / output md5; G2 changed bytes only at the declared places,
  `.tufin` / `.tuext` untouched; G3 section header; G4 data area = mask 0x04 + `CMB1` + zeros; G5 33 code bytes decode without
  gaps, rest zero, jumps only to own code or 0x696faf, no call / ret; G6 mask test at the entry; G7 records 1008 / 1015 retail;
  G8 a walk over the decoded code for masks 0x00 / 0x03 / 0x04 / 0x07 / 0xff and count 0..9: B289 creates below 4, the stage
  below 8 with bit 2 and below 4 without, eax untouched; G9 no branch in `.text` into 0x696fa9..0x696fae).
- A second run of `patch_combat.py` gives the same md5. `exe_patches.py check`: B294 = profile `b294`, no unknown; B289 =
  `b289` (`ours.combat` original). The contributor's `state1008_check.py` (PR #61): all required sites match.
- **Offline-proven**: the three compares above; the count has no array; the hook keeps every register and flag the original
  `jl` reads; mask 0 = B289.
- **Not proven / hypothesis**: what a creature shows when the limit refuses its chunkdoll (not traced); the frame-time and
  physics cost of 8 chunkdolls at once on the PC.
- Not run: `rebuild.py catena` (the earlier stage inputs were not at hand); no emulator gate (the walk of G8 replaces it for
  this branch-only code).

## 5. What the human should test in game (Steam, a build with stage 38)

1. DLC 2, a fight with 5 or more thralls (e.g. `dlc_yggdrasil_hall02`), mask 0x04 (default): beat them quickly one after the
   other; with 5 to 8 chunkdolls lying at once every beaten thrall should shatter.
2. A / B: write 0x00 to 0x1243000 at run time (bit 2 off) -> limit 4 as B289: the fifth thrall gets no chunkdoll while 4 lie;
   0x04 -> on again.
3. No crash and no visible stall while 8 chunkdolls lie (physics pool 112 of 405 bodies at most).
4. DLC 1 (knight thralls) and the base game: unchanged apart from the limit (the TU code has no DLC test, so the limit applies
   everywhere, as on the Xbox TU).

Report per try: level, number of chunkdolls at once, mask, crash yes / no, what the creature over the limit showed.
