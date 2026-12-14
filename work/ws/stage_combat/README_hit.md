# Stage 48 `hit` - hit structures and knockback force from the companion hit records, as the title update

Exe chain stage 48 on stage 47 `padshadow` (input `7c2b414cb52a98e2d877d8efebc1b4e0`, output
`dbea1eb7016484c6507cd391919dd7e1`). First built as stage 47 on stage 46 `climb` (input `ff579bbe`, output
`6b81833cf8ff477b324439a182da5b3d`); renumbered on padshadow = a new `IN_MD5`, a new row in `chain.py` and a new run (no
address depends on stage 46 or 47; padshadow writes only `.tufin` 0x1242f80..0x1242fc3 and the call 0x123df5c, which this
stage keeps frozen). Played 2026-12-12 as stage 47 on stage 46 (below); the stage 48 exe itself is not played. Number and
input md5 follow the final merge order. It uses the companion lookup of stage 44 (0x12438b9 = TU 0x822da918). The labels
keep their first names (`cmb47_*`).

## What the title update does

The DLC 2 thralls (870 viking / tutorial viking, 932 yeti, 944 armoured yeti) carry a companion (child data type 0x3d)
whose data holds hit records: count `[+0x2c]`, records of 0xc4 bytes at `[+0x28]`, record +0 = damage type, record +0xc
= a hit structure (same layout as the enemy's own structures D+0x50 + k x 0xb4), record +0x40 = knockback force. The
viking extension has 15 records: types 18 .. 27 (Lara's DLC 2 melee) and 1, 4, 0, 2, 2; flags (+0xc +0x14) 0x10000000
for 18 / 19 / 20 / 22 / 27, 0x50000000 for 21 / 23 / 24 / 25 / 26; force 3 (18 - 20, 22, 25), 9 (26), 12 (21), 18
(23, 24, 27) (`tools/thrall_hit_records.py`, Xbox = PC data). The PC loads the same data but has no reader for it.

| Part | PC = retail | TU |
|---|---|---|
| selector (ENEMY_IsValidJumpAnimTranslation) | PC 0x6159a0 = retail 0x823042a8, cdecl (&s, msg, D): msg+0x6e -> D+0x53c, else a table for damage types 0..16 (types 18..27 get no structure), redirect 0x613c70 (msg+0x64 -> D+0x758), answer bit 30 of s+0x14 | 0x82301dc0 takes the instance as a 4th argument; without msg+0x6e it first searches the companion's records for type == msg+0x50 and takes record + 0xc (0x82301de8..0x82301e48); only without a match the table; redirect (inline 0x82301f08..0x82301f80) and answer unchanged |
| its callers | decision 0x623410 (call 0x623429), hit reaction 0x63ad50 (call 0x63b157), ENEMY_PickAdjustAnimation 0x64f230 (call 0x64f338) | the same three (0x82301fc0, 0x823038d8, 0x82329810) pass the instance in r6: `mr r6, r31` / `mr r6, r28` / `mr r6, r27`; 0x82329810 hands on its r10 (retail and PC already read the position from that argument: `lvx128 v1, r10, 0x30`, PC `[ebp+0x28] + 0x30`) |
| knockback force | knockback 0x620650 = retail 0x822f9990: factor 3.0 (`fmul qword [0x8415e8]` at 0x620940) and -3.0 for the second call (`fld dword [0x845338]` at 0x620971) | 0x822f73a8: f13 = record +0x40 of the same companion record (0x822f77e4..0x822f783c), else 3.0 `[0x820526e8]`; f12 = f13 x factor; second call f1 = -f13 (0x822f7894) |
| knockback flag argument | second call 0x60eeb0 (= TU 0x822d6138) with argument 3 = 1 (retail `li r4, 1`) | `lbz r4, 0x60(r1)` (0x822f7890): the flag byte ENEMY_PickAdjustAnimation wrote into its argument 4 |

Without the stage the decision 0x623410 never sees a structure for Lara's DLC 2 blows, skips its flag tests and always
answers heavy - the plugin INI calls it "always the heavy reaction"; the knockback 0x620650 then ends at once (it needs
a structure with s+0x20 != 0, PC 0x6206ef / 0x6206f7), and where it runs it flies with 3.0. With the records the
decision tests the record's flags, ENEMY_PickAdjustAnimation picks from the record's structure, and the knockback runs
for the types whose record has s+0x20 = 1 (21 / 23 / 24 / 25 / 26 / 27, docs Befund-K1b) with their own force.

## The stage

- Code 0x1243a20 (408 B, `.tucmb`, behind the stage 45 code); assembled with clang (`asmx.py`).
- Mask dword 0x1243000: default 0xfffc -> **0x7fffc**; bits 16 / 17 / 18 tested in the third byte 0x1243002 (0x01 / 0x02
  / 0x04); every entry starts with `test byte ptr [0x1243002], <bit>`. A clear bit = stage 47 behaviour.
- Diagnostics counters (run time only, wrap, nothing in the exe reads them; 0 in the file): 0x1243080 selections from a
  companion record, 0x1243084 knockbacks with the record's factor, 0x1243088 second calls with flag byte 0.

| bit | part | site | entry |
|---|---|---|---|
| 16 (0x10000) | selector | the three calls 0x623429 / 0x63b157 / 0x64f338 (`call 0x6159a0` -> `call <stub>`); the stub passes (&s, msg, D, inst) with inst = argument 1 of 0x623410 (`[esp+0x1c]`), esi, `[ebp+0x28]`; `cmb47_sel`: msg+0x6e == 0 and a record of the type -> s = record + 0xc, redirect 0x613c70(msg, s) -> D+0x758, answer bit 30; otherwise `jmp 0x6159a0` (the PC selector with the same frame) | 0x1243a20 / 0x1243a47 / 0x1243a6b |
| 17 (0x20000) | knockback force | 0x620940 (6 B `fmul qword [0x8415e8]`) -> jmp + int3: record -> `fmul dword [record+0x40]`, else the moved instruction; 0x620971 (6 B `fld dword [0x845338]`) -> jmp + int3: record -> `fld dword [record+0x40]; fchs`, else the moved instruction | 0x1243b25 / 0x1243b59 |
| 18 (0x40000) | knockback flag | 0x620983 (8 B `push 1; push 1; lea ecx, [esp+0x30]`) -> jmp + 3 x int3: `push 1` (argument 4), then the byte `[E+0x19]` (argument 3; E = esp of 0x620650 after its prologue, written 0 at 0x6206cf and then by 0x64f230 through its argument 4) or 1, the moved `lea` | 0x1243b89 |

- The record lookup `cmb47_rec(inst, msg)` = stage 44 `cmb43_comp(inst)`, then the TU loop. One guard the TU does not
  have: a count above 256 is not read (PC answer), like the 64-entry guard of stage 44's regeneration list.
- The knockback calls the lookup twice (factor and second call); the TU loads f13 once. Nothing between the two sites
  changes the companion or the message (0x435470 vector scale, 0x617550 = brain+0x1254 |= 1, which retail and the TU
  have too), so both give the same record.
- Registers: the selector stubs are cdecl like 0x6159a0 (ebx / esi / edi / ebp kept); at 0x620940 / 0x620971 / 0x620983
  eax / ecx / edx are dead (the next instructions load them or push a slot that `fstp` overwrites), the FPU stack is the
  PC's (the lookup has no x87 code).

## Not in this stage

| Part | why |
|---|---|
| type 25 with a companion: sideways direction (TU 0x822f7558..0x822f75bc: z = 0, cross product with the vector 0x8207db80, z back, SafeNormalize3 0x8213e838) | not part of K-1 / the plugin; needs the PC twin of the TU's normalise and the PC place of the block in 0x620650 - own candidate |
| fourth TU caller of the selector 0x8233b580 (a TU-only function, catalogue candidate "callers not identified"): takes the animation from the selected structure's +0x12 instead of D+0x84a | its PC twin is not proven: 🔶 PC 0x651d70 has the same state-data shape (layer stride 0x19c, data+0x30 / +0x34 / +0x38 = -1, `movsx edx, word [edi+0x84a]` at 0x651df6) but the hit data offsets differ (+0x10 / +0x14 against TU +0x20 / +0x24); check: find the TU vtable slot that holds 0x8233b580 (`tools/ppc_xrefs.py refs`) and compare its state object with the PC vtable that holds 0x651d70 |

## Gates

Stage 48 on stage 47 `padshadow` (2026-12-12):

| gate | result |
|---|---|
| `patch_hit.py 47 48` twice | `dbea1eb7016484c6507cd391919dd7e1` both times; section md5 `1bb5d1917bce0a594d110e9b3e614df8` (the same as on stage 47); run on its own output: refused (input md5) |
| stage 46 + the padshadow bytes + the hit bytes of `6b81833c` | equal to the stage 48 output byte for byte; the two byte sets are disjoint (60 B padshadow, 417 B hit) |
| `check_hit.py 47 48`, `emu_hit.py 47 48` | 58 / 58, 313 / 313 |
| `emu_climb.py 45 48`, `emu_melee.py 44 48`, `emu_death.py 43 48`, `emu_difmedium.py 41 48`, `emu_combat2.py 40 48`, `emu_state1004.py 39 48` | 165 / 165, 71 / 71, 195 / 195, 34 / 34, 48 / 48, 34 / 34 |
| `emu_fin1008.py 48`, `check_fin1008.py 48`, `check_k2fix.py 48` (NEW only) | 18 / 18, all match, 10 / 10 |
| `emu_padshadow.py 46 48` | 23 / 25: the pad / Shift / focus / input cases pass; the two failing checks compare the whole file with padshadow's own patch (not applicable on a later exe, like the static gates of earlier stages) |
| `exe_patches.py check 48` / `diff 47 48` / `--selftest` | profile `b309`, no unknown entry; 8 ranges, all `ours.hit`; 23 / 23 |

First build, stage 47 on stage 46:

| gate | result |
|---|---|
| `patch_hit.py 46 47` twice | `6b81833cf8ff477b324439a182da5b3d` both times; section md5 `1bb5d1917bce0a594d110e9b3e614df8`; run on its own output: refused (input md5) |
| `check_hit.py 46 47` (capstone) | 58 / 58: changed bytes only at the mask / code / 6 sites; `.tufin`, `.tuext`, `.tuclb`, the `.tucmb` head with the stage 38 .. 45 code and cells, the sites of stages 38 .. 46, the PC selector, the redirect and the rest of the knockback byte-equal; decode without gap; entries start with their bit test; branches only to the declared targets; absolute operands only the mask byte, the counters and 3.0 / -3.0; no branch into a replaced site; no direct call of the PC selector left, 0x64f230 keeps its three callers |
| `emu_hit.py 46 47` (unicorn) | 313 / 313 (masks 0x7fffc, bit 16 / 17 / 18 cleared, 0xfffc): each selector call with 11 cases (record with / without bit 30, record before the PC table for type 0, no record, msg+0x6e, redirect 1, no companion, count 0, count 2, count 300) - s, answer, the redirect arguments and the counter; knockback factor and second factor for 5 cases (records 9 / 18 / 6, no record, no companion); flag argument for bytes 0 / 1 / 0x80 |
| `emu_climb.py 45 47`, `emu_melee.py 44 47`, `emu_death.py 43 47`, `emu_difmedium.py 41 47`, `emu_combat2.py 40 47`, `emu_state1004.py 39 47` | 165 / 165, 71 / 71, 195 / 195, 34 / 34, 48 / 48, 34 / 34 |
| `emu_fin1008.py 47`, `check_fin1008.py 47`, `check_k2fix.py 47` (NEW only) | 18 / 18, all MATCH, 10 / 10 |
| `exe_patches.py check 47` | profile `b309`, no unknown entry; 46 = `b304`, 45 = `b302` |
| `exe_patches.py diff 46 47` | 8 ranges, all catalogued (`ours.hit`) |

## Run-time plugin of the fork

TruShadowCombat 0.6.7 places the same parts (bits 16 / 17) as hooks at the same six bytes ([Hit] Translate /
TranslateKnockback, `SetupHit`). Since 0.6.30 it recognises the stage by its entries (each call / jump target starts with
`test byte ptr [0x1243002], <bit>`) and steps back; that test depends on no stage number, so it holds on stage 48 too
(offline twin of the plugin on `dbea1eb7`: bits 16 / 17 / 18 "in the exe, on", plugin steps back; on the padshadow exe
`7c2b414c` without this stage it places its own part as before). Its log line still names the stage "47". Bit 18 and the
instance for the launch callers 0x64f5ad / 0x65215d have no plugin twin (the plugin passed no instance there).

## Test in game

Played 2026-12-12 with the same code as stage 47 on stage 46 (exe `7f088e9d`, with the mission stage on top): a combo
makes the thrall fall at the end and it regenerates on repeat; a kick before the end of its life throws it far; a chain
plus a kick shatters a yeti; with bits 16 / 17 / 18 cleared at run time the thrall neither falls nor flies, the finisher
kick still works; counters 0x1243080 165 / 0x1243084 8 / 0x1243088 1. The stage 48 exe is not played; the list below
stays the test for it.

Exe 48 on the chain, DLC 2 hall02 tutorial thralls; `watch add 0x1243000 u32 cmbmask`, `watch add 0x1243080 u32
hitrec`, `watch add 0x1243084 u32 kbrec`, `watch add 0x1243088 u32 kbflag0`, then `watch log 200`.

| # | step | expected (TU) |
|---|---|---|
| 1 | a four-blow combo on a thrall, enemy state log on (`combo.trace`) | `hitrec` grows with every blow; 🔶 the reaction follows the record (Xbox reference X20: "Hit" up to the 4th blow, then Fall / Land / Getup) - without the stage every blow is heavy |
| 2 | heavy blows (types 21 / 23 / 24 / 26 / 27, the 4th blow of a chain) | `kbrec` grows; the thrall flies further than without the stage (force 12 / 18 / 9 instead of 3; without it the knockback did not run at all for these types) |
| 3 | the same on a base-game enemy without a companion | no change; `hitrec` / `kbrec` / `kbflag0` stay 0 |
| 4 | `write 0x01243002 00 force` (bits 16 / 17 / 18 off), repeat 1 - 2; back `write 0x01243002 07 force` | stage 47 behaviour; counters stand still |

`kbflag0` counts second knockback calls where the TU passes 0 instead of the PC's 1; what that flag changes in game is
not known (🔶; the callee 0x60eeb0 only stores it in its message at vector + 0x14).
