# B298 (number to be agreed) / exe stage 41 `combat2`: splash main target, impulse gate, hit speed as the TU

Input stage 40 `state1004` (`README_state1004.md`) on stage 39 `fin1008` (upstream PR #64) on stage 38 `combat` (PR #65),
md5 `db5b55ed1c59cabb322bc3a5a607e5f1`. Output `41_combat2.exe` md5 **`1148411a7f5e0c3210b1e01b08bce30b`** (catalogue
entry `ours.combat2`, profile `b298`). Three small parts of the title update's melee code, each behind one bit of the
stage 38 mask in `.tucmb`; no new section. Checked offline (static gate and an emulator gate) and played 2026-12-10 (bits 4 / 5; bit 3 not hit in a group yet).
The same three translations run in the fork as a run-time plugin (default on since Nov 2026).

| File | What |
|---|---|
| `patch_combat2.py` | stage 41 script: `patch_combat2.py IN.exe OUT.exe`; asserts the input md5, the stage 38 / 40 mask / marker / code / site, record 1004 as stage 40 wrote it, the fin mask 0x7f + `FIN1`, the PC bytes around each site; writes the code at 0x1243240 and the four sites; `.tufin`, `.tuext`, the stage 38 code and site, the stage 40 code and count cell and upstream's F4 site 0x6e68dc byte-equal before and after; writes `OUT.json` |
| `check_combat2.py` | read-only static gate (capstone): `check_combat2.py IN40.exe NEW.exe`; reads `NEW.json`; exit 0 = 28 / 28 PASS |
| `emu_combat2.py` | unicorn gate: runs the four sites on the stage 40 and the stage 41 image with made-up objects, masks on / off (bit 6 of stage 40 on / off too); exit 0 = 48 / 48 PASS |

Requirements: `capstone`, `unicorn` (`requirements.txt`), clang for `asmx.py`. Commands (repository root):
`python -I -B work/ws/stage_combat/patch_combat2.py IN40.exe OUT.exe`, `python -I -B work/ws/stage_combat/check_combat2.py IN40.exe OUT.exe`,
`python -I -B work/ws/stage_combat/emu_combat2.py IN40.exe OUT.exe`; in the chain: `chain.py` stage 41 `combat2`, `run_gates.py`
GATES `combat2` (static), `combat2emu` and `state1004emu41` (the stage 40 unicorn gate on the stage 41 output).

## 1. What it fixes

| Part | Bit | PC 1.1 = retail Xbox | Title update | PC site |
|---|---|---|---|---|
| 3a splash main target | 3 (0x08) | the melee splash `MeleeSplashDamage` (PC 0x6e68b0, retail 0x823dedc0) calls the area damage 0x69f1e0 (retail 0x8237b2a8) with 17 arguments; the area loop skips only the source instance (`cmp esi, edi`) - the main target of the swing gets the area hit on top of the direct hit | TU 0x823e1220 resolves the handle CM+0x48 (inline 0x823e1324..0x823e1348) and passes the instance as an 18th argument; the area function 0x8237ae88 skips it right after its self test (0x8237af64 `lwz r11, 0x32c(r1)`, `cmplw r11, r29`, `beq next`). The nine other TU callers pass zero | 0x6e692d (call), 0x69f224 (loop test) |
| 3b impulse gate | 4 (0x10) | Lara's contact-hit sender (PC 0x719050, retail 0x823def28) sends the impulse 0x91 to every hit target with force A+0x10 > 0; the receiver throws the enemy up | TU 0x823e1870..0x823e1884: `lwz r11, 0x10(r28)`, `lwz r10, 0(r11)`, `lwz r9, 4(r10)`, bit 0x00400000 set -> `bne 0x823e1934` (= PC 0x719398): no impulse | 0x7192da |
| 3c hit speed | 5 (0x20) | the hit message 0x11c gets msg+0x44 / +0x48 = 0 / 0 (`push 0` x 3 at 0x719169); the knockback 0x620650 then uses the record's s+0x30, which is 0 for types 21 / 26 (no knockback) | TU 0x823e169c `fctiwz f28` (A+0x10, the force) -> r7 -> msg+0x44, 0x823e16ac `fctiwz f29` (A+0x14) -> r8 -> msg+0x48, r9 = 0 -> msg+0x40 | 0x719169 |

## 2. Section `.tucmb` after stage 41

| `.tucmb` offset | Use |
|---|---|
| 0x000 | mask dword (file offset 0x62d000), **default 0x7c** (stage 38: 0x04, stage 40: 0x44) |
| 0x004 | marker `CMB1` |
| 0x008 | 3a: instance of the main target of the running splash call (0 = none), written by the call hook |
| 0x00c | stage 40: count of hit list clears, unchanged |
| 0x010..0x1ff | free data |
| 0x200..0x220 | stage 38 code (chunkdoll limit), unchanged |
| 0x240..0x2d2 | stage 41 code (147 B): `cmb_splash_call` 0x1243240, `cmb_area_loop` 0x1243261, `cmb_impulse` 0x1243287, `cmb_hitspeed` 0x12432ac |
| 0x2d3..0x2ff | free (45 B) |
| 0x300..0x372 | stage 40 code (state 1004 slots), unchanged |
| 0x373..0xfff | free code (3213 B) |

Mask bits: 0 / 1 reserved, 2 chunkdoll limit 8, **3 splash main target, 4 impulse gate, 5 hit speed**, 6 state 1004
(stage 40), 7..31 free. Bits 3..5 clear = stage 40 behaviour on these paths. The mask can be changed at run time (the
section is writable). The two stages share no byte besides the mask dword: stage 40 left 0x1243008 and 0x1243240..0x12432ff
free for this stage, and this stage asserts that the stage 40 code 0x1243300..0x1243372, the cell 0x124300c and record
1004 stay byte-equal.

## 3. Sites (VA, old, new)

| VA (file offset) | Old | New | What |
|---|---|---|---|
| 0x69f224 (0x29f224), 8 B | `3bf70f84c1050000` | `e93840ba00cccccc` | area loop test -> `jmp 0x1243261` + 3 x `int3` |
| 0x6e692d (0x2e692d), 5 B | `e8ae88fbff` | `e80ec9b500` | `call 0x69f1e0` -> `call 0x1243240` |
| 0x719169 (0x319169), 6 B | `6a006a006a00` | `e93ea1b200cc` | three `push 0` -> `jmp 0x12432ac` + `int3` |
| 0x7192da (0x3192da), 5 B | `8d54242052` | `e9a89fb200` | `lea edx, [esp+0x20]; push edx` -> `jmp 0x1243287` |
| 0x1243000 (0x62d000), 4096 B | md5 `c65c669a…` (stage 40) | md5 `d6af071b219db377f8b2cc9addf5ac31` | mask 0x7c, code at 0x1243240 |

Code (Intel syntax):

```
cmb_splash_call:  xor eax, eax; test byte [mask], 8; je +; lea eax, [edi+0x48]; push eax; call 0x5b39d0; add esp, 4
               +: mov [0x1243008], eax; jmp 0x69f1e0          ; returns to 0x6e6932 as before
cmb_area_loop:    cmp esi, edi; je 0x69f7ed                  ; PC / TU self test
                  cmp dword [ebp+4], 0x6e6932; jne 0x69f22c   ; only the splash call carries the main target
                  cmp edi, [0x1243008]; je 0x69f7ed; jmp 0x69f22c
cmb_impulse:      test byte [mask], 0x10; je +; mov edx, [ebx+0x10]; mov edx, [edx]; test dword [edx+4], 0x400000
                  jne 0x719398                                ; no impulse 0x91
               +: lea edx, [esp+0x20]; push edx; jmp 0x7192df
cmb_hitspeed:     test byte [mask], 0x20; je +; push 0; cvttss2si ecx, [eax+0x14]; push ecx; cvttss2si ecx, [eax+0x10]
                  push ecx; jmp 0x71916f
               +: push 0; push 0; push 0; jmp 0x71916f
```

Why the registers are free: 0x5b39d0 (the handle resolver, `inst && [inst+0x44] == handle+4`) is cdecl and the caller
does not use eax / ecx / edx after the area call (0x6e6932 reloads eax); edx at 0x7192da is written by the moved `lea`
and at 0x719398 by `mov edx, [edi+0xc4]`; ecx at 0x71916f is only the placeholder that `fstp [esp]` at 0x719170
overwrites; eax at 0x719169 is A (set at 0x719133, not written up to 0x719169); the flags are written again before any
read on every way out. No branch in `.text` targets the inside of a replaced site (G8).

## 4. Differences to the TU, open points

- 3a: the PC area function has no 18th argument, so the main target is noted in a cell and matched only in a call that
  returns to 0x6e6932 (`[ebp+4]`). The TU's other nine callers pass zero, so the result is the same.
- 3b: the TU loads `[[inst+0x10]]+4` without a null test; the stage does the same (the fork's plugin added null tests).
- 3c: `cvttss2si` truncates toward zero as `fctiwz`; for NaN / out of range it gives 0x80000000 (`fctiwz` 0x7fffffff).
  **Not in this stage**: the TU block before it (0x823e160c..0x823e1674) copies a substitute attack record `[CM+0xc8]`
  (10 words) over A for attack type 0x1b (27) when the handle at gameTracker+0x1284 resolves to another instance than the
  hit one; the PC reads A as retail does. Neither the plugin nor this stage ports it.
- Upstream's `up.splash` (fin F4, 0x6e68dc, the doppelganger type remap) is a different site and stays byte-equal.
- Stage 40 (state 1004) and this stage touch different paths: state 1004 runs when Lara enters a combo record, these parts
  run in the contact hit and the splash. The hit list check of the contact sender (0x7190ad) is before the sites of 3b / 3c.

## 5. Checks, what is proven and what is not

- `check_combat2.py IN40 NEW`: **28 / 28 PASS** (G1 md5; G2 changed bytes only at the declared places, `.tufin` / `.tuext` /
  stage 38 code and site / F4 site / stage 40 code, count cell and record 1004 byte-equal; G3 data area; G4 147 code bytes
  decode without gaps, zero up to the stage 40 code and behind it; G5 jumps only to own code or the declared ways back, one
  call 0x5b39d0, no ret; G6 every part tests its own bit first; G7 the four sites; G8 no branch into a replaced site).
- `emu_combat2.py IN40 NEW`: **48 / 48 PASS** (3c: arguments 0 / -3 / 250 for A+0x10 = 250.75, A+0x14 = -3.5 with bit5,
  0 / 0 / 0 without and on stage 40, esp -12; 3b: four flag words x five masks, skipped only with bit4 and 0x400000; 3a: the
  call reaches 0x69f1e0 with return 0x6e6932 in both exes, the cell holds the main target with bit3, 0 without, 0 for a stale
  or missing handle; the loop test for self / noted target / other caller / cell 0; masks with and without bit 6).
- `emu_state1004.py IN39 NEW` on the stage 41 output: **34 / 34 PASS** (record 1004 slots 0 / 1 behave as on stage 40).
- A second run of `patch_combat2.py` gives the same md5. `exe_patches.py check` on stage 41: profile `b298` with no
  unknown entry (`ours.combat`, `ours.fin1008`, `ours.state1004` and `ours.combat2` patched); on stage 40 and 39
  `ours.combat2` reads original; `diff` stage 40 -> 41: 6 ranges, all catalogued; `--selftest` 23 / 23.
- In game 2026-12-10 (exes 38 + 39 + 40 + 41): bits 3 - 5 set = thralls stay on their feet (no impulse 0x91), hits carry
  the attack force (msg+0x44 200 / +0x48 1); mask 0xc4 at run time = 0x91 on every punch, msg+0x44 0 / +0x48 0.
- **Not proven**: the exe part of bit 3 (splash main target) - not hit in a group yet.

## 6. What the human should test in game (Steam, a build with stages 38 + 39 + 40 + 41)

Each part can be switched at run time with its mask bit (0x1243000; A = bit set, B = bit clear; keep bit 6 = 0x40 set):

1. 3b impulse gate (bit 4, 0x10), base game tutorial or DLC 2: punch / kick a standing enemy at an edge. B: every hit throws
   it up (it can fall over the edge); A: enemies whose flag 0x400000 is set are not thrown up by the contact hit.
2. 3c hit speed (bit 5, 0x20): melee hits on enemies of hit types 21 and 26. B: no knockback (record s+0x30 = 0); A: they are
   pushed back with the attack force.
3. 3a splash main target (bit 3, 0x08): a melee splash attack (e.g. the DLC 2 finisher splash) on a group. B: the main target
   takes the direct hit and the area hit; A: only the direct hit, the others the area hit.
4. The punch combo of stage 40 still lands every punch with the mask 0x7c (X X X X on one thrall in `dlc_yggdrasil_hall02`).
5. No crash, no stall in a long melee fight with the mask 0x7c.

Report per try: level, mask, part, what the enemy did, crash yes / no.
