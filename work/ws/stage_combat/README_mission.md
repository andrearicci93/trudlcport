# Stage 49 `mission` - a level started from the game, as the title update (dialog accept case 8)

Exe chain stage 49 on stage 48 `hit` (input `dbea1eb7016484c6507cd391919dd7e1`, output
`817b2ddc362bb9adc85177b892589704`). First built as stage 48 on the first hit build (input `6b81833c`, output
`7f088e9d2bc601689bb10daf178f704f`); renumbered = a new `IN_MD5`, a new row in `chain.py` and a new run (no address
depends on the stage number). Played 2026-12-12 as stage 48 and as stage 49 (below). Number and
input md5 follow the final merge order. It continues stage 42 `difmedium` at the same place: stage 42 jumps from 0x77e8c0
to its cave and back to 0x77e8c7, where this stage starts. Names keep their first numbers (`mis48_*`).

## What the title update does

Pause menu -> DLC -> mission screen -> yes opens a yes / no dialog with action 8 (generalbank script 104 function 9 on
PC, 134 on the TU, the same branch). Its accept handler `ScriptDialogYesNo::RegisterAcceptChanges` (PC 0x77e790, retail
0x824796a0, TU 0x8247f0c0) starts the level in case 8 (PC jump table 0x77e97c entry 7 = 0x77e8a9).

| Part | PC = retail | TU (case 8 0x8247f2c8..0x8247f580) |
|---|---|---|
| name test | `cmp ebp, ebx / je 0x77e94a` (ebp = name, ebx = 0) | `0x8247f2d0` name 0 -> out |
| tailoring reset | none | `0x8247f2d8..0x8247f3a0` - stage 42 `difmedium` |
| unit rule | none: always selection 1 | `0x8247f3c8..0x8247f500`: five byte-compare loops (= strcmp) against the table 0x820760f8 (stride 0x14: `dlc_level2_start`, `dlc_level3_start`, `dlc_level4_start`, `dlc_level5_start`, `dlc_level6_start`); a match -> r4 = 0, else r4 = 1 |
| level start | retail 0x824798a8 `MainTracker_UILoadLevel(&name, 1, 0, 0)`; PC inlines it at 0x77e8c0..0x77e8e3 (= f27 0x77e170's 4th-argument-0 tail 0x77e411..0x77e434: selection byte 0xfae8d9 = 1, `+0x90 = 0` twice, level request 0x5dfb20(name, 0)) | `0x8247f510` `MainTracker_UILoadLevel(&name, r4, 0, 1)`; the function is unchanged by the TU (0x8247d818 = retail 0x82477dc0 = PC f27 0x77e170); the 4th argument 1 runs the new-game block with the reset 0x821fe9a8 (PC 0x556940, called at 0x77e283), which zeroes the chosen costume words +0x210 / +0x20e / +0x20c |
| tail | 0x77e8e3..0x77e8fe: top screen vf+0x148, f7 0x4be580, f19 0x4be5e0 | `0x8247f514..0x8247f56c`, the same calls |
| render hold | none | `0x8247f570..0x8247f57c` `stb 0, 0x1f94(0x829be044)` = byte 0x829bffd8 (retail 0x829bfee8, PC 0xdb94de, written on the PC through 0x5bfdf0(b)) |

The prints of the TU case ("Attempting to load level: %s", "... without costume/weapon selection.", "... WITH
costume/weapon selection on loading screen.") have no PC counterpart (the PC print 0x6457a0 is a plain `ret`).

Without the stage a DLC 2 start from inside a game shows the outfit screen and keeps the costume chosen earlier in the
session (fork log 2026-11-10 21:12: DLC 1 -> pause -> DLC -> DLC 2 -> yes loaded Lara in the chosen outfit); with it the level load takes the unit default (`lara_doppelganger`, which the chain's `up.tuload`
turns into `doppelganger_casual`).

## What the stage does

Mask dword 0x1243000, default 0x7fffc -> 0x1ffffc, bits tested in byte 0x1243002; every entry starts with
`test byte ptr [0x1243002], <bit>`.

| Bit | Site (bytes) | Code | Bit clear |
|---|---|---|---|
| 19 (0x08) | 0x77e8c7 (28 B: `mov [eax+0x90], ebx` .. `add esp, 8`, the rest of the inlined call behind stage 42's jump; no branch into it, stage 42's cave is the only way in) -> `jmp 0x1243bb8` + 23 x int3 | `mis48_case8` 0x1243bb8: `sel = mis48_rule(name)` (0x1243c07, the five compares against the table 0x12430a0), `f27(&{name}, sel, 0, 1)` (the name slot on the stack is the DataValue f27 reads `[args]` from), `jmp 0x77e8e3`; f27 stores sel as the selection byte and keeps ebx / esi / edi / ebp | the 28 moved bytes (call relocated) and `jmp 0x77e8e3` = stage 48 |
| 20 (0x10) | 0x77e8f9 (5 B, `call 0x4be5e0`; next `jmp 0x77e94a`, which loads eax again) -> `call 0x1243c3f` | `mis48_tail`: `call 0x4be5e0`, `mov byte [0xdb94de], 0` | `jmp 0x4be5e0` = stage 48 |

Data: 0x12430a0 the unit table (5 x 0x14, zero padded, as the TU's). Diagnostics counters (run time only, wrap, 0 in the
file, nothing in the exe reads them): 0x124308c case-8 starts through the rule, 0x1243090 of them without the selection,
0x1243094 render-hold clears. Order inside the case as the TU: tailoring (stage 42, bit 7), rule, UILoadLevel, tail,
hold.

## Not in this stage

- **FlagReset** of the fork plugin TruDlc2Player (a new game tracker clears the doppelganger flag): the PC tracker
  constructor 0x71c2d0 is `memset(this, 0, 0x1310)` (only call 0x722445), the TU's 0x82413878 `memset(r3, 0, 0x1320)`;
  both clear +0x1244. The chain's player init (`up.tuload`, 0x1236020) stores +0x1244 = 1 as the TU's DoppelgangerInit
  0x82412c84. Nothing to translate; the plugin's switch only clears its own copy of the flag.
- **CostumeReset / CostumeResetIntoDlc2** of the same plugin: they rebuild the outcome of the TU mission start for PC
  paths the TU does not have (TruMenu's direct level change) or that were not compared on the TU (the game's continue
  path, 🔶). The TU code behind them is the new-game reset of this stage.
- **DialogHoldClear** (the TU's same hold store after cases 4 and 6, TU 0x8247f1dc / 0x8247f2b4): other cases, own
  topic (plugin default 0).
- The TU costume mapping 857 <-> 11 in save / load / spawn (plugin `[Costume] TuMapping`, default 0): save format, open.

## Gates

Stage 49 on stage 48 `hit` (2026-12-12): `patch_mission.py 48 49` twice `817b2ddc362bb9adc85177b892589704` (section md5
`0471db17052706a10d9b8d8d7197a258`), on its own output refused; stage 49 = stage 46 + the padshadow bytes + the bytes of
`7f088e9d`, byte for byte (the two byte sets disjoint); `check_mission.py 48 49` 61 / 61, `emu_mission.py 48 49` 233 / 233,
`emu_hit.py 47 49` 313 / 313, `emu_climb.py` 165 / 165, `emu_melee.py` 71 / 71, `emu_death.py` 195 / 195, `emu_combat2.py`
48 / 48, `emu_state1004.py` 34 / 34, `emu_fin1008.py` 18 / 18, `check_fin1008.py` all match, `check_k2fix.py` 10 / 10
without the title update image (G5 SKIP), 15 / 15 with it (`--tu`); `exe_patches.py check 49` profile `b310`.

First build, stage 48 on stage 47 `hit` (the gate names below keep that numbering):

| Gate | What | Result |
|---|---|---|
| `check_mission.py IN47.exe NEW.exe` (capstone) | input / output md5, changed bytes only at the mask, code, table and 2 sites, the frozen ranges (sections, stage 38 .. 47 code and sites, case 8 head / tail, f27, f19, hold setter), mask, decode, entries, branch targets, absolute operands, table = TU table, site bytes, moved bytes, no branch into the sites | 61 / 61 |
| `emu_mission.py IN47.exe NEW.exe` (unicorn) | case 8 from 0x77e8a9 with 15 names (the five units, near misses, other units) on stage 47 and 48, 12 masks (bits 19 / 20 and stage 42's bit 7 on / off): f27 arguments, level request, counters, registers; no name; the tail with 8 masks; the stage 42 tailoring fields on stage 48 | 233 / 233 |

`emu_difmedium.py` stops at 0x77e8cd, inside the site this stage replaces, and does not run on stage 48; part 3 of
`emu_mission.py` checks its five fields there. Commands (repository root): `python -I -B
work/ws/stage_combat/patch_mission.py IN48.exe OUT.exe` (clang in PATH), `python -I -B
work/ws/stage_combat/check_mission.py IN48.exe OUT.exe`, `python -I -B work/ws/stage_combat/emu_mission.py IN48.exe
OUT.exe`.

## Test in game

Played 2026-12-12 with the same code as stage 48 on the first hit build (exe `7f088e9d`): step 1 no outfit selection,
the doppelganger, counters 1 / 1 / 1; step 2 the outfit and weapon selection, counters 2 / 1 / 2; step 3 (bits off) the
selection comes in DLC 2, counters stand; main menu -> DLC -> DLC 2 unchanged. TruDlc2Player 0.12 recognised the stage
(bits 19 / 20 on). The stage 49 exe `817b2ddc` was played the same day: DLC 2 -> pause -> DLC 1 with the outfit and
weapon selection, DLC 1 -> pause -> DLC 2 without it, counters 2 / 1 / 2; TruDlc2Player 0.12 again recognised bits 19 / 20
in the exe. The list below is the test for it.

Exe 49, TruLink: `watch add 0x1243000 u32 cmbmask`, `watch add 0x124308c u32 mis_start`, `watch add 0x1243090 u32
mis_nosel`, `watch add 0x1243094 u32 mis_hold`.

1. In DLC 1: pause -> DLC -> DLC 2 -> yes: no outfit screen, DLC 2 starts with the doppelganger; `mis_start` and
   `mis_nosel` +1, `mis_hold` +1.
2. In DLC 2: pause -> DLC -> DLC 1 -> yes: the outfit screen appears; `mis_start` +1, `mis_nosel` unchanged, `mis_hold`
   +1.
3. `write 0x01243002 07 force` (bits 19 / 20 off), step 1 again: the outfit screen appears (stage 48 behaviour); back
   with `write 0x01243002 1f force`.
