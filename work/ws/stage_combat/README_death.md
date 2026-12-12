# Stage 44 `death` - the death chain of the DLC 2 thralls, as the title update

Exe chain stage 44 on stage 43 `k2fix` (input `3c500b5fc9c73f88fb74c979f57bd7a5`, output
`2b8fe4493979c6b4d555f164d9a28eb7`). Checked offline (static and unicorn gates); **not tested in game yet**. Number and
input md5 to be agreed: they follow the final merge order (the script asserts its input md5; renumbering = a new
`IN_MD5`, a new row in `chain.py` and a new run).

## What the title update does

The DLC 2 thralls (870 viking / tutorial viking, 932 yeti, 944 armoured yeti) load a child object whose data has type
0x3d (the "extension"). The TU builds a companion instance from it in the enemy init (0x822da800) and its readers
(0x822da918) ask "is it there" and read its data. Retail and PC 1.1 load the same child but build nothing, so every
place below behaves as without a companion.

| Part | TU | what the TU added | PC 1.1 / retail |
|---|---|---|---|
| T3 notification 33 | death check 0x822f6578 (0x822f6638 `li r4, 0x21`) | lethal hit that regenerates: PlayNotification(33) before RegenerateDeath; the level scripts react (hall02: the finisher hint 23101 / hint_17) | no notification |
| T3 Land exception | 0x822f6644..0x822f6660 | an enemy in layer-0 state Land gets no switch (T2 decides at the landing) | switch |
| H6 notification 34 | RegenerateDeath Exit 0x8235e338 (0x8235e384 `li r4, 0x22`) | the same body, then PlayNotification(34) | Exit only |
| H7 / H8 finisher | RegenerateDeath / Regenerate messages 0x8235e3a8 / 0x8235e998 (new blocks 0x8235e3ec..0x8235e470 / 0x8235e9b8..0x8235ea3c) | message 0x11c with data, a companion and data+0x50 == 0x10 or (+0x64 == 1 and +0x50 == 1): death switch 0x823258c8(inst, 1, 0, 1, 7, 0, (0, 0, 1, 0)) and PlayNotification(38), return 1 | the PC handler; the chain's fin F3 does the kind 7 only in doppelganger mode and without 38 |
| H1 regeneration list | ShouldRegenerate 0x8235ece8 (0x8235ed04..0x8235ede0) | after the same preconditions the companion's list (+0x40 count, +0x44 entries of 0xc {type, -1 = any; subtype, 0 = any; flag bit 0}) before the tune list | tune list only |
| T2 Land landing | Land slot 9 0x82328aa0 (0x82328d24..0x82328d78) | IsDead and a companion whose data byte +0x18 is 0: PlayNotification(33), RegenerateDeath with the 2-byte data {([state data+0x30] >> 1) & 1, 1} via 0x8230c050, return its result | LandDeath |
| H4 Land slot 13 | 0x82329060 (TU-only) | -1 -> 6 for RegenerateDeath / Death with a companion (lets T2's switch through) | -1 |
| T5 | hit reaction 0x823038d8 (0x8230390c..0x82303a78) | companion, LP brain+0x2c64 not above the amount data+0x4c, ShouldRegenerate no: v = (+0x70 ? data+0x10 : [data+0x30]+0x20) - (+0x72 ? data : inst+0x20), v.z = 0, normalised (zero unless finite and > FLT_MIN, 0x8213e838 / 0x820d7be8), type 0x19: v x (0, 0, -1, 0); death switch kind 7 with v; return the amount (0x8230443c) | the PC hit reaction |

## PC partners

| what | PC | evidence (the script asserts the bytes) |
|---|---|---|
| object table | 0xdb7400, 0xcc entries of 0x24 (+8 object, +0xc id, +0xe state) | lookup 0x54e930 (`b9 0c74db00`, stride `83c124`, count `3dcc000000`) |
| object fields | +0x2c child id list, +0x5c data, +0x60 name pointer | loader 0x54e22e / 0x54e667, 0x5bf0ed; instance +0x50 = object +0x5c at 0x5ba84c |
| PlayNotification | 0x77a540 (thiscall manager, n; ret 4), manager [0xfae880] | the script event handler 0x768a20 calls it the same way |
| EnterRegenerateDeath | 0x682780 (call at 0x6203fb in the death check 0x620380) | query 0x182, state 0x8afa4c |
| RegenerateDeath Exit | vtable 0x85b104 = 0x67eeb0 (thiscall, ret 0x10) | body = TU 0x8235e338 without the notification |
| message slots 10 | vtables 0x85b0fc / 0x85b15c = the stage 30 fin F3 wrappers 0x12422eb / 0x1242301, which end in 0x682490 / 0x682680 | fin `patch_fin.py` F3 |
| ShouldRegenerate | 0x67f040 (cdecl inst, type, subtype, flag byte), callers 0x6203e4 / 0x6824b9 / 0x6826d3 | tune record 0x614610 = TU 0x822d3d38 |
| Land | slot 9 0x65b174 (IsDead 0x620350 -> LandDeath), slot 13 vtable 0x858c90 = 0x641d30; switch with data 0x63d4a0 (the Getup branch 0x65b1b8 uses it) | RegenerateDeath slot 3 = empty copier 0x7987b0 |
| death switch | 0x641650 (cdecl inst, vec16 *, u8, ptr, u8, kind, u8; movaps from the vector) | |
| hit reaction | 0x63ad50, site 0x63ad82 (`mov edi, [ebp+0xc]; cmp dword [edi+0x64], 1`), epilogue 0x63b312 | PC hit vector twins 0x63cad4 / 0x63cb08 |

## The stage

- Code 0x1243400 (1345 B, `.tucmb`, behind the stage 42 code), data 0x1243040..0x1243080. Assembled with clang through
  `work/ws/dlc2_tuport/exe_build/asmx.py` (as stage 30 `fin`); `check_death.py` decodes it with capstone.
- Mask dword 0x1243000: default 0xfc -> **0x3ffc**; bits 8..13 are tested in the second byte 0x1243001. Every entry
  starts with `test byte ptr [0x1243001], <bit>` (`f6 05 01 30 24 01 xx`): a plugin recognises the stage by that
  instruction at a site's target. A clear bit = the stage 43 behaviour of that part.

| bit | part | sites | entry |
|---|---|---|---|
| 8 (0x100) | notification 33 at the death check and in T2 | call 0x6203fb (0x682780 -> cmb43_lethal) | 0x1243400 |
| 9 (0x200) | notification 34 after the RegenerateDeath Exit | vtable 0x85b104 | 0x1243451 |
| 10 (0x400) | finisher hit with a companion: kind 7 + notification 38 | vtables 0x85b0fc / 0x85b15c (not taken = the fin F3 wrapper as before) | 0x1243486 / 0x12434b6 |
| 11 (0x800) | companion regeneration list first | calls 0x6203e4 / 0x6824b9 / 0x6826d3 (0x67f040 -> cmb43_regen; 0x67f040 itself unchanged) | 0x12434e6 |
| 12 (0x1000) | Land: T2 at the landing, slot 13 answers 6, T3 Land exception | jmp 0x65b181 (6 B), vtable 0x858c90, inside cmb43_lethal | 0x12435f5 / 0x124359c |
| 13 (0x2000) | T5 | jmp 0x63ad82 (7 B) | 0x1243655 |

- Companion lookup `cmb43_comp` 0x12438b9 (cdecl inst -> data or 0): brain `[[[inst+0x2d0]]+0x2ec]` present, then the
  first child id (at most 64) whose object table entry has state 2, an object, `[o+0x5c] != 0`, `[o+0x60] != 0` and u16
  `[[o+0x5c]+2] == 0x3d` - the test of the chain's `fin_hasext` (stage 30), returning the data pointer. No state is kept.
- The T5 vector lives in a 16-aligned cell (0x1243050, written per call, read by the death switch at its start); SSE1
  only (movups / subps / mulss / sqrtss / divss / shufps / comiss). A null `[data+0x30]` with +0x70 = 0 takes the PC way
  (the fork's plugin translation falls back there too; the TU would read it).
- Not in this stage: Vaulted Enter / step chain / clock (TU 0x8232b630; needs brain fields the PC brain has no room for),
  T-M3 MeleeAttack slot 13 (belongs to the melee stage), the TU companion instance itself (lifetime, pool).

## Gates

| gate | result |
|---|---|
| `patch_death.py 43 44` twice | `2b8fe4493979c6b4d555f164d9a28eb7` both times; section md5 `c29e31312274582dc36a59cb51420b60`; run on its own output: refused (input md5) |
| `check_death.py 43 44` (capstone) | 43 / 43: 1271 changed bytes, 0 outside the mask / data / code / 10 sites; `.tufin`, `.tuext` (with the stage 43 K2 word), the stage 38 / 40 / 41 / 42 code, cells and sites, ShouldRegenerate, the heads of the death check and the hit reaction byte-equal; 382 instructions without gap; every entry starts with its bit test; calls / jumps only to the declared functions; 6 x `ret` + 4 x `ret 0x10`; notifications 33 / 33 / 34 / 38 with the manager; both death switch calls with (1, 0, 1, 7, 0); no branch into the two multi-byte sites |
| `emu_death.py 43 44` (unicorn) | 195 / 195 printed checks (masks 0x3ffc, each stage 44 bit cleared alone, 0xfc): regeneration list at all three calls (15 list / companion / brain / tune record cases), notification 33 + Land exception, notification 34, finisher block on both slots (8 cases), Land slot 13 (4 next states x companion) and slot 9 (5 cases), T5 (11 cases: vectors against a single-precision model of the plugin's translation, type 0x19 crossed, zero vector, st0 = amount, frame popped, PC way with the flags of `cmp [data+0x64], 1`) |
| `emu_combat2.py 40 44`, `emu_state1004.py 39 44`, `emu_difmedium.py 41 44` | 48 / 48, 34 / 34, 34 / 34 |
| `emu_fin1008.py 44`, `check_fin1008.py 44`, `check_k2fix.py 44` (NEW only) | 18 / 18, all MATCH, 10 / 10 (the TU image proof G5 SKIP without the image) |
| `exe_patches.py check 44` | profile `b301`, no unknown entry; 43 = `stage43`, 42 = `b299`, 41 = `b298` with `ours.death` original |
| `exe_patches.py diff 43 44` | 13 ranges, all catalogued (`ours.death`, the two vtable slots also `up.fin`) |

## Test in game (not run)

Exe 44 on the chain, hall02 tutorial thralls (DLC 2, EnemyHP Medium = stage 42 or the options).

| # | step | expected (TU) |
|---|---|---|
| 1 | knock a thrall down with punches until it lies regenerating | the finisher hint (hint_17) appears once (notification 33) |
| 2 | let it stand up | the hint closes, the punch / kick hint comes back (notification 34) |
| 3 | next thrall down, finisher (type 16 hit) while it lies | it dies (kind 7, shatters), the hint closes at once (notification 38) |
| 4 | heavy attack as the last hit | it regenerates instead of dying (companion list entry {2 Heavy, 0, 0}) |
| 5 | kick (Y at the combo end) when its LP <= 130 | it dies at once and shatters (T5: type 25 is on no list) |
| 6 | thrall killed in the air / on landing | it regenerates at the landing (T2), not LandDeath |
| 7 | mask 0x1243000 = 0xfc (all stage 44 bits clear), repeat 1 - 5 | stage 43 behaviour: no hint from 33, a heavy last hit kills |
