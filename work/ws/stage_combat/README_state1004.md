# B297 (number to be agreed) / exe stage 40 `state1004`: Lara's punch combo hits with every punch, as the TU

Input stage 39 `fin1008` (#64 stacked on stage 38 `combat`, B294) md5 `58129c149895a20e09cd371d8cdb1b1e`.
Output `40_state1004.exe` md5 **`db5b55ed1c59cabb322bc3a5a607e5f1`** (catalogue entry `ours.state1004`, profile `b297`).
Checked offline (code reading, byte comparison, capstone gate, unicorn gate) and played 2026-12-10 (exes 38 + 39 + 40):
combo X X X X chains, every punch hits, the clear count at 0x124300c goes up once per combo record.

| File | What |
|---|---|
| `patch_state1004.py` | stage 40 script: `patch_state1004.py IN.exe OUT.exe`; asserts the input md5, the `.tucmb` layout of stage 38 (mask 0x04, `CMB1`, free data / code), the fin mask 0x7f, the table push 0x768b99 -> 0x1238d00, record 1004 = {1004, 0x75e020, 0, 0x75e060, 0, 0, 0}, the bytes of every function it calls; `.text`, `.tufin`, the rest of `.tuext`, the stage 38 code and site byte-equal before and after; writes `OUT.json` (sites, labels) |
| `check_state1004.py` | static gate (capstone): `check_state1004.py IN39.exe NEW.exe`; reads `NEW.json`; exit 0 = 25 / 25 PASS (`run_gates.py` GATES `state1004`) |
| `emu_state1004.py` | unicorn gate: `emu_state1004.py IN39.exe NEW.exe`; exit 0 = 34 / 34 PASS (`run_gates.py` GATES `state1004emu`) |

Commands (repository root, clang for `asmx.py` in PATH): `python -I -B work/ws/stage_combat/patch_state1004.py IN39.exe OUT.exe`,
then the two gates with `IN39.exe OUT.exe`.

## 1. What it fixes

The DLC 2 punch combo X X X X runs the chart records 752 > 755 > 754 > 753 (Y: 760 / 762 / 759). Each punch's contact goes
through the sender 0x719050, which adds the target to the player's hit list (+0xa4, 8 slots; add-if-absent 0x6e6990 at
0x7190ad) and drops the contact when the target is already listed. So the list must be emptied between the punches.

| Image | Record 1004 of Lara's state machine (machine 1) | Combo |
|---|---|---|
| Xbox TU | table 0x82757948: {0x8245efc8, **0x8245efc8**, 0x8245f050}; slot 1 = re-enter (the state was already active in the previous chart record) | every punch hits (20 / 40 / 60, kicks 130 / 100 / 70) |
| Xbox retail | {0x8245ba70, 0, 0x8245baa0} | only the first punch hits |
| PC 1.1 / chain | {0x75e020, 0, 0x75e060} (on the chain: record 0x1239c18 of the table copy 0x1238d00 in `.tuext`) | only the first punch hits |

TU 0x8245efc8: unless the bool state parameter 0x415 is set, clear the list; then 0x823dfc98(player) (moved-equal to the PC's
0x7036c0). The PC enter 0x75e020 clears always (no parameter test) and then runs 0x7036c0; it has no slot 1.

## 2. Layout in `.tucmb` (stage 38's section; no new section, no header change)

| VA | Use |
|---|---|
| 0x1243000 | mask dword, default 0x04 -> **0x44** (bit 6 = this stage) |
| 0x1243004 | marker `CMB1` (stage 38) |
| 0x1243008 | **left free** (planned cell of the proposed `combat2`, bits 3 - 5) |
| 0x124300c | count of hit list clears done by this stage (diagnostics; a test can read it) |
| 0x1243240..0x12432ff | **left free** (planned code of the proposed `combat2`, 147 B) |
| 0x1243300..0x1243372 | code, 115 B: `cmb_1004_slot0` 0x1243300, `cmb_1004_slot1` 0x1243312, `cmb_1004_tu` 0x1243320 |

Sites outside the section: record 1004 slots 0 / 1 at 0x1239c1c (8 B, file 0x623c1c): `20e07500 00000000` ->
`00332401 12332401`. Slot 2 (0x75e060) stays. Nothing in `.text`, nothing in `.tufin`.

## 3. Code

```
cmb_1004_slot0:  test byte ptr [0x1243000], 0x40 ; je 0x75e020 (bit clear: PC enter) ; jmp cmb_1004_tu
cmb_1004_slot1:  test byte ptr [0x1243000], 0x40 ; jne cmb_1004_tu ; ret (bit clear: PC has no slot 1)
cmb_1004_tu:     push 0 ; ecx = agent ; push 0x415 ; call 0x783f50 (parameter node, thiscall, ret 4)
                 node? ecx = node ; push &flag ; push 0x415 ; call 0x784c20 (bool parameter, thiscall, ret 8)
                 flag set -> skip the clear
                 else: ecx = [[0xfadb58]+0x504] (player) ; call 0x6e6950 (clear +0xa4..+0xc0) ; add [0x124300c], 1
                 add esp, 4 ; ecx = player ; jmp 0x7036c0 (as the PC enter does)
```

Every slot entry starts with `test byte ptr [0x1243000], 0x40` (`f6 05 00 30 24 01 40`), so a run-time plugin can tell the
stage from the PC handlers without a fixed address. Not ported: the TU's print stub has no PC twin with an effect
(0x6457a0 is `ret`).

## 4. Checks (2026-12-10)

| Check | Result |
|---|---|
| `patch_state1004.py` twice | same md5 `db5b55ed1c59cabb322bc3a5a607e5f1` |
| `check_state1004.py 39 40` | **25 / 25 PASS** (G1 md5; G2 104 changed bytes, all at declared places, `.text` / `.tufin` / rest of `.tuext` / stage 38 code and site / the two places left for `combat2` byte-equal; G3 data area; G4 27 instructions, no gap; G5 branch and call targets, one `ret`; G6 the mask test at both entries; G7 only record 1004 of the table changed; G8 parameter id twice, stack balanced) |
| `emu_state1004.py 39 40` | **34 / 34 PASS** (stage 39 slot 0 = PC enter, slot 1 empty; stage 40 with masks 0x44 / 0x40 / 0xff, slots 0 and 1, parameter 0x415 clear / set / 2 / node absent: list cleared or kept, counter, tail 0x7036c0 with ecx = player and the stack as at the entry; masks 0x04 / 0x00 / 0xbf: slot 0 = stage 39, slot 1 returns at once) |
| `exe_patches.py check` 40 | profile `b297`, no unknown entry (`ours.combat` + `ours.fin1008` + `ours.state1004` patched); stage 39 = `b293` |
| `exe_patches.py check` B294 / B289 | `b294` / `b289`, `ours.state1004` original |
| `exe_patches.py diff` 39 -> 40 | 3 ranges, all catalogued |
| `exe_patches.py --selftest` | 23 / 23 |
| `rebuild.py catena`, `run_gates.py` | not run (intermediate exes not at hand) |
| game (2026-12-10, exes 38 + 39 + 40) | T1: combo X X X X chains, every punch hits, 0x124300c up once per combo record; T2 - T5 not reported |

## 5. Stacking with the proposed `combat2` (bits 3 - 5)

`combat2` uses 0x1243008 and 0x1243240..0x12432d2; this stage leaves both free and uses neither bit 3 - 5. To put `combat2`
on top of this stage (as stage 41) its script needs only: the input md5 `db5b55ed1c59cabb322bc3a5a607e5f1`, the expected
input mask 0x44 (instead of 0x04) and the new default `0x44 | 0x38 = 0x7c`; its free-area asserts must skip 0x124300c and
0x1243300..0x1243372. In the catalogue its section site then `takes_over` `ours.state1004`.

## 6. What the human should test in game (Steam, a build with stages 38 + 39 + 40)

| # | Test | Expected |
|---|---|---|
| T1 | DLC 2 `dlc_yggdrasil_hall02`, one thrall, X X X X (mask 0x44, default) | punches 2 - 4 hit (thrall health drops 20 / 40 / 60); the dword 0x124300c counts up |
| T2 | as T1, X X Y | the kick 760 hits too |
| T3 | write 0x04 to 0x1243000 at run time (bit 6 off), X X X X | only the first punch hits (stage 39 behaviour); 0x124300c stays |
| T4 | 0x44 again, a long fight with several thralls | no crash; finishers (743) unchanged |
| T5 | base game / DLC 1 melee (if any reaches state 1004) | unchanged apart from the list clear on re-enter (the TU code has no DLC test) |

Report per try: level, mask, which punches hit, crash yes / no.
