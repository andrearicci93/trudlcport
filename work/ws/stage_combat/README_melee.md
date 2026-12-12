# Stage 45 `melee` - the enemy state MeleeAttack, as the title update

Exe chain stage 45 on stage 44 `death` (input `2b8fe4493979c6b4d555f164d9a28eb7`, output
`9b92cf01635594c5a9c91c39fd57b61b`). Checked offline (static and unicorn gates); **not tested in game yet**. Number and
input md5 to be agreed: they follow the final merge order (the script asserts its input md5; renumbering = a new
`IN_MD5`, a new row in `chain.py` and a new run). It uses the companion lookup of stage 44 (0x12438b9) for T-M3.

## What the title update does

State object MeleeAttack 0x8aea00, vtable 0x85912c (retail state 0x82779a74 -> vtable 0x8206d160, TU 0x82779cf4 ->
vtable 0x8206d450). The TU changed three of its slots:

| Part | slot | TU | what the TU changed | PC 1.1 = retail |
|---|---|---|---|---|
| T-M1 | 10 messages (PC 0x666350) | 0x82330d40, 0x82331164..0x8233117c | messages 0x15 / 0x8a (anim end / anim kind 8) and 0xbe set data+0xa4 = 2 (end the attack) only when the message data pointer is 0; otherwise return 0 (0x82331578) | 0x15 / 0x8a always, 0xbe unless the data points at the instance itself |
| T-M2 | 7 Enter (PC 0x65c7b0) | 0x8232fb48, 0x8232fd6c..0x8232fd8c | after "record+8 bit 24 -> brain+8 \|= 0x800000": if record+8 bit 2 is clear, brain+0xc \|= 1 (the bit message 0xcb sets, PC 0x66670e / TU 0x8233155c) | no such line |
| T-M3 | 13 interruption (vtable 0x859160 = 0x642f40) | 0x82330830, 0x823308f4..0x8233092c | where retail answers -1, Vaulted (0x8ae8bc) and - with the companion (0x822da918) - RegenerateDeath (0x8afa4c) may interrupt: answer `next ? [next+4] : 0` | -1 |

## The stage

- Code 0x1243960 (192 B, `.tucmb`, behind the stage 44 code); assembled with clang (`asmx.py`).
- Mask dword 0x1243000: default 0x3ffc -> **0xfffc**; bits 14 / 15 tested in the second byte 0x1243001 (0x40 / 0x80);
  every entry starts with `test byte ptr [0x1243001], <bit>` like stage 44. A clear bit = stage 44 behaviour.

| bit | part | site | entry |
|---|---|---|---|
| 14 (0x4000) | T-M1 | jump table 0x66672c entry 0 (0x6663c7 -> cmb44_msg0) and entry 5 at 0x666740 (0x6663b8 -> cmb44_msg5): data == 0 -> 0x6663c7 (+0xa4 = 2), else the default 0x666721 (return 0) | 0x1243960 / 0x1243979 |
| 14 (0x4000) | T-M2 | 0x65c9ea (10 B `mov eax, [esi+0x50]; movsx ecx, word [eax+0x1f8]`) -> jmp + 5 x int3: the TU test, `or dword [edi+0xc], 1`, the two moved instructions, back to 0x65c9f4 | 0x1243997 |
| 15 (0x8000) | T-M3 | vtable 0x859160: calls 0x642f40 with the same self / arguments; -1 + Vaulted -> 0x670400(next); -1 + RegenerateDeath + companion (stage 44 `cmb43_comp`) -> 0x670400(next) | 0x12439bf |

- The byte table 0x666764 is asserted: index 0 only for 0x15 / 0x8a, index 5 only for 0xbe (same case sets in the
  retail / TU tables 0x82331cbc / 0x82330dd8).
- T-M1 and T-M2 share bit 14 (the fork's run-time plugin switches them together with `[Melee] Translate`).

## Gates

| gate | result |
|---|---|
| `patch_melee.py 44 45` twice | `9b92cf01635594c5a9c91c39fd57b61b` both times; section md5 `e3b94c81b62c31db4ba539142b69a17e`; run on its own output: refused (input md5) |
| `check_melee.py 44 45` (capstone) | 35 / 35: changed bytes only at the mask / code / 4 sites; `.tufin`, `.tuext` (with the stage 43 K2 word), the `.tucmb` head with the stage 38 .. 44 code and cells, the sites of stages 38 .. 44, the message slot head and the other jump table entries byte-equal; decode without gap; entries start with their bit test; branches only to the declared targets; no branch into the 10-byte site |
| `emu_melee.py 44 45` (unicorn) | 71 / 71 (masks 0xfffc, bit 14 cleared, bit 15 cleared, 0x3ffc): T-M1 both entries with data 0 / set; T-M2 record+8 bit 2 clear / set / with bit 24 (brain+0xc 0x10 -> 0x11 only when clear), eax / ecx and registers kept; T-M3 Vaulted (with and without companion), RegenerateDeath with / without companion, Death, Fall, a non -1 answer |
| `emu_death.py 43 45`, `emu_combat2.py 40 45`, `emu_state1004.py 39 45`, `emu_difmedium.py 41 45` | 195 / 195, 48 / 48, 34 / 34, 34 / 34 |
| `emu_fin1008.py 45`, `check_fin1008.py 45`, `check_k2fix.py 45` (NEW only) | 18 / 18, all MATCH, 10 / 10 |
| `exe_patches.py check 45` | profile `b302`, no unknown entry; 44 = `b301`, 43 = `stage43` with `ours.melee` original |
| `exe_patches.py diff 44 45` | 6 ranges, all catalogued (`ours.melee`) |

## Test in game (not run)

Exe 45 on the chain, DLC 2 hall02 tutorial thralls.

| # | step | expected (TU) |
|---|---|---|
| 1 | let a thrall attack and hit it while it swings (enemy state log on) | MeleeAttack ends on its own anim end, not on a message that carries data (T-M1) |
| 2 | knock a thrall into Vaulted while it attacks | the state log shows MeleeAttack -> Vaulted (T-M3) |
| 3 | lethal blow while it attacks | the state log shows MeleeAttack -> RegenerateDeath (T-M3 with the companion) |
| 4 | mask 0x1243000 = 0x3ffc (bits 14 / 15 clear), repeat 1 - 3 | stage 44 behaviour |
