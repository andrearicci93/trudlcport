# Stage 42 `difmedium` - tailoring reset to Medium in the dialog accept case 8, as the title update

Exe chain stage 42 on stage 41 `combat2` (input `1148411a7f5e0c3210b1e01b08bce30b`, output
`c0730dfb0d935923576b699aead53b61`). Checked offline (static and unicorn gates) and played 2026-12-10 (EnemyHP 0 -> 1, see "Test in game"). Number to be
agreed.

## What the title update does

`ScriptDialogYesNo::RegisterAcceptChanges` (TU 0x8247f0c0, retail 0x824796a0, PC 0x77e790) switches on the pending
action; case 8 starts the level named by the dialog (pause menu -> DLC -> mission screen -> yes). TU 0x8247f2c8..0x8247f3a0:

| TU | what |
|---|---|
| 0x8247f2c8..0x8247f2d0 | name = local 0x60; 0 -> leave the case |
| 0x8247f2d4..0x8247f2e0 | store of local 0x64 (PC `[0xfae914] = [esp+0x10]`) |
| 0x8247f2e4 | print "Resetting player tailoring to Medium difficulty." |
| 0x8247f2e8..0x8247f3a0 | EnemyHP, AmmoAdj, PlayerHP, SavingGrabAdj: `0x822a2b50(name, old, 1)` and game data +0x3efa0 / a4 / ac / b0 = 1; then +0x3efb4 = 1 |
| 0x8247f3a4.. | level rule and `UILoadLevel` |

This is word for word the body of the TU tailoring setters 0x824be628 / 680 / 6d8 / 730 / 788 (script natives `(8,120)`
f6..f10) with the value 1. 0x822a2b50 is GameMetrics `SendSettingChangedMetric` (telemetry). Retail (0x82479884) and PC
1.1 (0x77e8a9) have no reset: a lowered step stays when a DLC is started from the game. With EnemyHP on Easy the DLC 2
thralls get half their hit points (tutorial thrall 250 instead of 500).

## PC partners

| what | PC | evidence |
|---|---|---|
| setters f6..f10 | 0x6e75a0 / 0x6e75e0 / 0x6e7620 / 0x6e7660 / 0x6e76a0 | strings EnemyHP 0x85ddf8, AmmoAdj 0x85de00, PlayerHP 0x85de08, SavingGrabAdj 0x85de14; registered as natives 6..10 by 0x7aede0; `v <= 2 ? (0x6457a0(name, old, v), [[0xc59264] + 0x3ef98 / 9c / a4 / a8 / ac] = v)` |
| `SendSettingChangedMetric` | 0x6457a0 | a single `ret` (2143 callers) - metrics are compiled out of the PC build |
| fields | +0x3ef98 / 9c / a4 / a8 / ac | TU +0x3efa0 / a4 / ac / b0 / b4 (the setters' names); the PC initialiser 0x6e7500 sets all five to 1 |
| case 8 | 0x77e8a9 (jump table 0x77e97c entry 7) | `cmp ebp, ebx / je 0x77e94a` (ebp = name, ebx = 0), `[0xfae914] = [esp+0x10]`, `eax = [0xc59268]`, then the inlined `UILoadLevel(name, 1, 0, 0)` 0x77e8c0..0x77e8e3 |

## The stage

- Site 0x77e8c0 `mov byte ptr [0xfae8d9], 1` (7 B, the first instruction of the inlined UILoadLevel: after the name test
  and the [0xfae914] store, before the level request - the TU's place) -> `jmp 0x1243380` + `int3 int3`.
- Code 0x1243380 (73 B, `.tucmb`, behind the stage 40 code): `test byte ptr [0x1243000], 0x80 / je` to the moved
  instruction; `push eax` (eax is read at 0x77e8c7 `mov [eax+0x90], ebx`); five times `push 1 / call setter / add esp, 4`
  in the TU's order; `pop eax`; the moved `mov byte ptr [0xfae8d9], 1`; `jmp 0x77e8c7`. ecx / edx are written again before
  they are read (0x77e8cd / 0x77e8e8); the setters keep ebx / ebp / esi / edi.
- Mask dword 0x1243000: default 0x7c -> **0xfc** (bit 7 on). Bit 7 clear = stage 41 behaviour (the moved instruction only).
- Not the jump table entry 7: a run-time tool of the fork checks that entry before it replays the case. The code is written
  as bytes by the script (no assembler needed).
- Not in this stage: the TU's byte store after the case (`stb 0, 0x1f94(0x829be044)` = PC 0x5bfdf0(0), the pause menu's
  render-clock hold), and the TU's main-menu reset (script 134 function 9 - script data, not exe code).

## Gates

| gate | result |
|---|---|
| `patch_difmedium.py 41 42` twice | `c0730dfb0d935923576b699aead53b61` both times; section md5 `4593cae68cc7a8d9c75c7b5dd1a546ab` |
| `check_difmedium.py 41 42` (capstone) | 27 / 27: 79 changed bytes, 0 outside the site / mask / code; `.tufin`, `.tuext`, the stage 38 / 40 / 41 code, cells and sites, the rest of case 8 and the jump table byte-equal; the code decoded instruction by instruction; no branch into the site |
| `emu_difmedium.py 41 42` (unicorn) | 34 / 34: case 8 from 0x77e8a9 to 0x77e8cd with the five fields at 0 / 2 / mixed / 1: stage 42 with bit 7 -> all 1, setters called in the TU order; bit 7 clear and stage 41 -> unchanged; selection byte, [0xfae914], `[[0xc59268]+0x90]`, ebx / esi / edi / ebp / esp and eax kept; no name -> leaves at 0x77e94a, nothing set |
| `emu_combat2.py 40 42` (stage 41 gate on the stage 42 output) | 48 / 48 |
| `emu_state1004.py 39 42` (stage 40 gate on the stage 42 output) | 34 / 34 |
| `exe_patches.py check 42` | profile `b299`, no unknown entry (`ours.combat`, `ours.fin1008`, `ours.state1004`, `ours.combat2`, `ours.difmedium` patched) |
| `exe_patches.py check 41` | `ours.difmedium` original |
| `exe_patches.py diff 41 42` | 3 ranges, all catalogued (`ours.difmedium`) |

## Test in game (2026-12-10: steps 1 - 3 played, step 4 not run)

Played on exes 38 + 39 + 40 + 41 + 42: DLC 1 -> pause menu -> DLC -> DLC 2 -> yes sets EnemyHP 0 -> 1; the tutorial thrall
has 500 and the yeti 750 hit points. The mask test (step 4, 0x7c) was not run; the four other fields were not read.

| # | step | expected |
|---|---|---|
| 1 | Options: set the enemy health (player tailoring) away from Medium; DLC 1; read `[[0xc59264]+0x3ef98]` | the set value (0 = Easy) |
| 2 | Pause menu -> DLC -> DLC 2 -> Yes | DLC 2 starts; `[[0xc59264]+0x3ef98]` = 1, the four other fields 1 |
| 3 | DLC 2 hall02, tutorial thrall | 500 hit points (Easy: 250) |
| 4 | mask byte 0x1243000 = 0x7c, repeat 1 - 2 | the value stays as set (PC 1.1 behaviour) |
