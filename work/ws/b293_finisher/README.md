# B293 / exe stage 39 `fin1008`: TU finisher Y (state 1008) and ThrallFatalityEnd (state 1015 exit) in x86

Input stage 38 `combat` (B294, `work/ws/stage_combat/patch_combat.py`) md5 `85e9e2cce9f189462c3549a4728f26ed`.
Output `39_fin1008.exe` md5 **`58129c149895a20e09cd371d8cdb1b1e`** (from the input by `patch_fin1008.py`; `check_fin1008.py`
all MATCH, `emu_fin1008.py` 18 / 18). Renumbered from stage 38: the script was first built on stage 37 `tu77bd80`
(`746e02d9...` -> `97de9ef2db54f37683b78bdbd466008f`, also by `exe_chain/tools/rebuild.py catena`); stage 38 `combat` shares
no byte with it, so only the input md5 changed. The measurements below were taken on that B289 form.
Everything here is **offline** (code reading, byte comparison, emulation). Nothing was run in game.

Files in this folder (the listings, mutated exes and outputs used during the analysis are not in the repository: they
are game code or game-derived; regenerate them with the tools below from your own images)

| File | What |
|---|---|
| `patch_fin1008.py` | stage 39 script: `patch_fin1008.py IN.exe OUT.exe`, asserts input md5, cave zero / unreferenced, retail words, writes 4 sites |
| `fin1008_asm.py` | assembler source of the inserted code (clang via `work/ws/dlc2_tuport/exe_build/asmx.py`); `python -I -B fin1008_asm.py` re-assembles and compares with the bytes embedded in the patch script (`IDENTICAL`) |
| `check_fin1008.py` | read-only static check (building blocks, sites, decode, call / data targets, references into the cave); exit 0 = all MATCH |
| `emu_fin1008.py` | unicorn gate, 18 scenarios; exit 0 = 18 / 18 PASS (`run_gates.py` SINGLE entry `fin1008`) |
| `ppcdis.py IMG A B`, `vmx128.py` | PPC listing tool: capstone for scalar code, own VMX128 decoder for opcodes 4 / 5 / 6 (IMG = the Xbox image, `work/xbox_exe/tru_patched.bin` TU / `tru_base.bin` retail) |
| `x86dis.py EXE A END`, `pelib.py` | x86 listing / PE helpers (PC = the stage 37 exe) |

Requirements: `capstone` (`requirements.txt`) for the check and the listing tools, `unicorn` (`pip install unicorn`, not
in `requirements.txt`, as for the other emulation gates) for `emu_fin1008.py`, clang only for `fin1008_asm.py` (the patch
script embeds the bytes). Commands (repository root): `python -I -B work/ws/b293_finisher/patch_fin1008.py IN.exe OUT.exe`,
`python -I -B work/ws/b293_finisher/check_fin1008.py EXE`, `python -I -B work/ws/b293_finisher/emu_fin1008.py EXE`; in the
chain: `work/ws/exe_chain/tools/rebuild.py catena` (stage 39) and `run_gates.py` (SINGLE `fin1008`, `fin1008s`).

## 1. VMX128 decoder (capstone does not decode Xenon VMX128)

`vmx128.py` decodes the VX128 forms with the encodings and masks of Xenia's opcode table: VX128_1 loads / stores
(`w & 0x7f3`: 195 lvx128, 451 stvx128, 1027 lvlx128 ...), op 5 arithmetic (`w & 0x3d0`), op 6 `vrlimi128` (`w & 0x730` = 1808),
`vspltw128`, `vspltisw128`, `vcsxwfp128`, `vrsqrtefp128`, `vcmpeqfp128`, ... Register fields VD = bits 21..25 | bits 2..3 << 5,
VB = bits 11..15 | bits 0..1 << 5, VA = bits 16..20 | bit 5 << 5 | bit 10 << 6. Capstone decodes some of these words as
POWER9 instructions (`vcmpneb.`, `vcmpequd`), which do not exist on Xenon; opcodes 4 / 5 / 6 go through `vmx128.py` first.
Sanity: every prologue `stvx128 v127, r1, r12` (r12 = -0x40 / -0x30) pairs with the epilogue `lvx128 v127, r1, r0` (r0 the same
value) in all listed functions; the decoded `vrlimi128` sequence builds (0, 0, 0, 1) from the constants 0.0 / 1.0, which the PC
twin 0x438d00 stores at the same place (+0x10). Only the words that occur in the listed functions were checked.

## 2. The TU handlers (semantics, read from the TU listings)

Records (7 u32: id, slot 0..5). Retail Xbox 0x82758774 record 1008 = `{0x3f0, 0, 0, 0, 0, 0x8245bb30, 0}` (= PC), TU 0x82758940
= `{0x3f0, 0x8245f7b0, 0, 0x82455a38, 0x8245fa40, 0, 0}`; retail 1015 (0x82758800) `{0x3f7, 0x8245bcd8, 0, 0x8245bd48, 0, 0, 0}`,
TU 1015 (0x827589cc) `{0x3f7, 0x8245fde8, 0, 0x8245fe58, 0, 0, 0}` (offline, words read from both images).

**Enter 0x8245f7b0** (r3 = machine M):
1. `ch = [[M+8]+0x280]+0x14 + u16[[M+4]+2] * 0x320` (anim channel of the machine's section).
2. `h = 0x823dd138([g+0x504], 7)` (g = gameTracker, TU global 0x829892b0); `h != 0` -> `M+0x4f4 = h[0]`, `M+0x4f8 = h[1]`;
   `t = h[0]` if `h[0] && [h[0]+0x44] == h[1]`, else 0. `h == 0` leaves +0x4f4 / +0x4f8 as they were.
3. `0x82455a38(fmt, ...)` - a `blr` (debug print, no effect). Its arguments read `[t+0x10]` / `[t+0x58]` even when t = 0
   (a latent NULL read on the Xbox when the handle object is stale; not ported - hypothesis that it never fires in practice).
4. Steer (same code as the tick, below).

**Tick 0x8245fa40**: `t = [M+0x4f4]` if non-zero and `[t+0x44] == [M+0x4f8]`, else 0; then steer:
- busy = `g && [g+0x31c] && byte [g+0x320] && u16 [[g+0x31c]+0x40] == 2` -> channel mode 2:
  `ch+0x00 = [M+8]+0x20` (instance position), `ch+0x10 = (0, 0, 0, 1)`, `ch+0x20 = [e+0x28] - 1.0f` with
  `e = [ch+0x80] + byte[ch+0xf8] * 0x70`, `ch+0x24 = 2`; return.
- `t == 0` -> return (channel left as it is).
- `face = 0x82457b28(&buf, t, 1)`; `point = t+0x20`, or `[player]+0x20` when `[t+0x14] & 0x400000`
  (player = `[0x82efb458+0xc]`); `n = 0; 0x82463af8(&n, M, 0)`.
- `n > 0` -> mode 3: `ch+0x00 = point`, `ch+0x10 = face`, `ch+0x20 = (float)n * 100.0f`, `ch+0x24 = 3`;
  else mode 3 with `ch+0x20 = (float)(s16[[ [ch+0x80]+0x24 ]+0x34] * s16[...+0x32])`.

**Empty 0x82455a38**: `blr`.

**Exit 0x8245fe58** (record 1015 slot 2, string at 0x82072148 "[CombatManager::ThrallFatalityEnd] Enemy Didn't Chunk from
Fatality, Chunking them explicitly on exit."): `CM = [g+0x504]`; if `[CM+0x48] && [[CM+0x48]+0x44] == [CM+0x4c]`:
debug print (blr), `v = [player]+0x20 - t+0x20`, `v.z = 0.0f`, `0x823258c8(t, 0, 0, 0, 0, 1, v)`. Then always
`CM+0x48 = CM+0x4c = 0`, `CM+0x1fc &= ~0x40000000` (the retail 1015 slot 2 0x8245bd48 does the same clear, offline).

**TU 1015 slot 0 0x8245fde8** = retail 0x8245bcd8 with the targeter immediate 6 -> 7: `t = target-of(CM, 7)`; t valid and not
flag 0x400000 -> `CM+0x48 = {t, [t+0x44]}`; `CM+0x1fc |= 0x40000000`. PC 0x75e0e0 -> 0x71d8c0 is the same with `push 7`
(`up.s4.slot7`). Not changed by this stage.

**PC record 1008 slot 4 0x76d9a0** (= retail 0x8245bb30, same structure; retail pushes 6, PC 7): `t = 0x71caf0(CM, 7)`,
`gameTracker+0x1270 = FaceTarget(t)`, `gameTracker+0x1260 = t+0x20` (player+0x20 when t = 0 or flag 0x400000). No channel write:
on PC / retail the leap is the animation's root motion.

## 3. TU callee -> PC function (evidence)

| TU | PC | Evidence | Level |
|---|---|---|---|
| 0x823dd138 targeter(CM, slot) -> handle* | 0x71c9a0 (thiscall, `ret 4`) | same control flow: `CM+0x1fc` bit 0x800 -> 0, bit 0x40 -> `CM+0x20` handle with refcount release, `g+0x788` test -> g+0x540 (TU g+0x544, see 4), else `[targeter array][slot]` -> 0x719f00 (TU 0x82404568). TU 0x823dd260 = `inner + handle check` = PC 0x71caf0 (calls 0x71c9a0 then 0x5b39d0); PC 1015 slot 0 / 1008 slot 4 call it at the place where retail / TU call 0x823db298 / 0x823dd260 | offline |
| targeter slot 7 | PC slot 7 | targeter i is built by ctor 0x71dc30 with data `0x124221f(i)` -> `.tuext` 0x123e421 (stage s4): 6 -> level+0x468, **7 -> level+0x478**, 8 / 9 table. TU data getter 0x82402208 jump table: 6 -> +0x468, **7 -> +0x478**. Retail PC 0x6ecc10: 6 -> +0x478. So TU 7 = our exe's 7 = retail data slot 6 ("PC slot 6" of the contributor) | offline |
| 0x82457b28 FaceTarget(out, t, 1) | 0x76a750 (cdecl, returns out) | TU = retail 0x82454758 (2 args, called by retail slot 4 where PC slot 4 calls 0x76a750) plus a prologue calling 0x8213fbe8 (atan2 via 0x8268b670, pure) and 0x820d7948 (angle wrap, pure) whose results are dropped; flag 1 only changes the path for t = 0 (the TU callers never pass t = 0). Main path identical on all three: `dir = t+0x20 - [[player]+0x90]+0x30`, `dir.z = 0`, normalize, quaternion (PC 0x49d270 / 0x70b9e0) | offline |
| 0x82463af8 n(&n, M, 0) | 0x75f3e0 (cdecl, 2 args) | r5 = 0 selects key 0x11b in the TU; PC hard-codes `push 0x11b; push 0x11b`; same tests `[r+2] == 0x23`, `[r+4] == 0xe1`, same channel / entry walk (0x438970 = TU inline), `n = (int)(entry.+4 * 0.01)` (PC 0x850408 = TU 0x8207dd48 = 0.01 double); the 0xe1-mismatch path writes no n on both, so the caller zeroes n (TU and port) | offline |
| inline mode 2 stores | 0x438d00 thiscall(ch, &pos, t), `ret 8` | writes +0 pos, +0x10 (0x84111c 0.0, 0.0, 0.0, 0x841134 1.0), +0x20 t, +0x24 2 = the TU stores | offline |
| inline mode 3 stores | 0x438dc0 thiscall(ch, &face, &point, t), `ret 0xc` | +0x10 face, +0 point, +0x20 t, +0x24 3 | offline |
| inline frame count | 0x43e480 thiscall(ch, &face, &point), `ret 8` | `t = s16[[ch+0x80]+0x24]+0x34 * s16 ...+0x32` (movsx / imul / fild), +0x24 3 - same as the TU lhz / extsh / mullw / fcfid | offline |
| 0x823258c8 death switch(t, r4, r5, r6, r7, r8, v1) | 0x641650 cdecl(t, &v, a3, a4, a5, a6, a7) | both: `t && [t+0x2d0] && [[t+0x2d0]]+0x2ec`, reset of `X+0x2c60`, message {v * -1.0 (TU 0x82052664 / PC 0x841130), +0x10 dword, +0x14 kind, +0x18 byte, +0x19 kind == 5 or 7, +0x1a byte, +0x1b flag}. Field by field: TU r4 -> +0x18 = PC a3; TU +0x10 always 0 (r5 ignored) = PC a4 = 0; TU r6 -> +0x1a = PC a5; TU r7 kind -> +0x14 = PC a6; TU r8 -> +0x1b = PC a7. So TU `(t, 0, 0, 0, 0, 1, v)` = PC `(t, &v, 0, 0, 0, 0, 1)` (= the contributor's claim). The fin stage F3 uses the same mapping (`0x641650(inst,&vec,1,0,1,7,0)`) | offline |
| retail clear | 0x6e66d0 thiscall(CM) | `0x5b39f0(&CM+0x48, 0)` (= {0, 0}), `CM+0x1fc &= 0xbfffffff` = TU `stw 0 / stw 0 / rlwinm 0,2,0` | offline |
| 0x82455a38 | not ported (no effect) | `blr` | offline |
| handle check / set | 0x5b39d0 / 0x5b39f0 | bytes as in `state1008_check.py` (`[obj+0x44] == id`; `{obj, obj+0x44}`); the inserted code inlines the check like the TU | offline |

## 4. Structure offsets PC vs Xbox (checked, not assumed)

| Field | PC | Retail Xbox | TU | Evidence |
|---|---|---|---|---|
| gameTracker pointer | `[0xfadb58]` | `[0x82988f30]` | `[0x829892b0]` | all used with +0x504 = CM in the 1008 / 1015 handlers |
| gameTracker +0x504 CM, +0x31c, +0x320 | same | same | same | twin functions PC 0x764e67 / retail 0x82468be4 / TU 0x8246db4c (`+0x504`, `+0x31c`, `cmp 0x1f0`, `+0x320`, reads +0x70..+0x74) |
| gameTracker +0x1260 / +0x1270 | same | same | same | PC / retail slot 4; TU still has 24 / 25 `li 0x1260 / 0x1270` sites |
| gameTracker +0x540 (targeter fallback) | +0x540 | +0x540 | **+0x544** | PC 0x71ca90, retail 0x823db238, TU 0x823dd200: the TU inserted 4 bytes before +0x540 (not used by the port: the port calls the PC targeter) |
| [g+0x31c] record | 0x84-byte element of the level array `[level+0x630]`, count +0x62c | stride 0x84 (0x8240df38) | same reader field list | PC 0x5d7a80 (stride 0x84) / retail 0x8240dec4; the reader of +0x38..+0x5c: PC 0x765098..0x7651ae (`movsx word [x+0x40]`), retail 0x82468e30, TU 0x8246ddc4 (identical lhz offset lists) -> **+0x40 is a 16-bit field on all three** |
| machine +4 (chart, u16 +2 = section), +8 (instance) | same | same | same | TU ctor 0x82482648 `stw 4 / 8`, PC 0x75f3e0, PC dispatcher 0x7857d0 |
| machine +0x4f0..+0x4fc (+0x530 ...) | in use (byte +0x4f0, u16 +0x4f4, +0x4f8, +0x4fc section, PC 0x7873c0 / 0x783496) | same (retail ctor 0x8247c724) | **moved to +0x500..+0x50c** (TU ctor 0x82482674): the TU inserted 0x10 bytes; TU +0x4f4 / +0x4f8 (the kept handle) **do not exist on the PC** | offline |
| instance +0x20 position, +0x280 anim component, +0x14 channels, stride 0x320 | same | same | same | PC 0x75f3e0 / 0x7226de, TU 0x82463b58 |
| channel +0x00 / +0x10 / +0x20 / +0x24 / +0x80 / +0xf8, entry stride 0x70 (+0x28, +0x58), [+0x80]+0x24 -> +0x32 / +0x34 | same | - | same | PC helpers 0x438970 / 0x438d00 / 0x438dc0 / 0x43e480 vs the TU inline code |
| object +0x14 flag 0x400000, +0x20, +0x44 id | same | same | same | PC slot 4 / 0x71d8c0 / 0x5b39d0 |
| player | `[0xe7f094]` | `[0x82efb358+0xc]` | `[0x82efb458+0xc]` | PC slot 4 vs retail slot 4; retail vs TU FaceTarget (`+0x90` body) |
| CM +0x48 / +0x4c handle, +0x1fc flags | same | same | same | PC 0x71d8c0 / 0x6e66d0 vs retail / TU 1015 slot 0 / 2 |

Constants: TU 0x8207d544 = 1.0f, 0x8207d538 = 0.0f, 0x8207d53c = 100.0f, 0x8207dd48 = 0.01 (double), 0x82052664 = -1.0f;
PC 0x841134 = 1.0f, 0x84111c = 0.0f, 0x841640 = 100.0 (double; the PC twin 0x75f4db uses it for the same n * 100),
0x850408 = 0.01, 0x841130 = -1.0f. `(float)n * 100` gives the same single on both: n -> single is exact for |n| < 2^24 and the
x87 product is exact before the single store; `[e+0x28] - 1.0f` likewise (one rounding to single).

## 5. PC state machine: slots and calling convention

Record words are pushed by 0x785600 -> 0x7843a0 into the state node: slot 0 -> node+0x20, slot 1 -> +0x24, slot 2 -> +0x30,
slot 3 -> +0x34, slot 4 -> +0x28, slot 5 -> +0x2c. Callers (all `push machine; call eax; add esp, 4` = cdecl, one argument,
result ignored; a 0 slot is skipped, the getters 0x7846xx / 0x7849xx return the node's own word, no parent fallback):
- 0x785a30 (enter walk): slot 1 if the state was already active (0x781dc0), else **slot 0**;
- 0x785ae0 (second enter walk): slot 5 if already active, else slot 4;
- 0x7859a0 (exit walk): **slot 2** for each state that is left;
- 0x7857d0 (per frame, while `machine+0x500`): **slot 3**.
The argument is the machine (`ecx` of the walk), the object with +4 / +8 that the TU handlers receive in r3: the PC handler
0x75f550 (state 231 slot 0) passes its argument to 0x75f470 -> 0x75f3e0, which reads +4 / +8 like the TU. Slot numbering
PC = Xbox: the same records hold the same handlers at the same indices (1015: slot 0 targeting / slot 2 clear on retail Xbox and
PC; 1008 slot 4). Offline.

## 6. Design

- **Code** in `.tufin` (RWX) 0x1242d70..0x1242f76 (518 B), **data** 0x1242d60..0x1242d6b (machine, object, id; zero in the
  file). The run 0x1242d0a..0x1243000 is zero in the input with no absolute dword and no call / jmp rel32 pointing into it
  (`exe_chain/tools/freespace.py` and the asserts of the patch script). 0x1242d10..0x1242d50 is left free for the not installed
  `b269_crash/patch_aa_mask.py` (it asserts zero there). Free after this stage: 0x1242f76..0x1243000 (138 B) and 0x1242d0a..0x1242d60.
- **Kept handle**: the TU keeps it in machine+0x4f4 / +0x4f8, which on the PC are other fields (section 4). The port keeps
  {machine, object, id} in the data area; the tick uses it only for the same machine. Same as the TU, enter does not clear it
  when the targeter returns 0.
- **Record 1008** (used table `.tuext` 0x1238d00 + 141 * 28 = 0x1239c6c, the push at 0x768b99): `{1008, enter 0x1242d71, 0,
  empty 0x1242d70 (ret), tick 0x1242dcb, **0x76d9a0**, 0}`. **Record 1015** (0x1239cf8): slot 2 `0x75e0f0` -> exit 0x1242f09.
  The retail table 0x8b0a50 is not touched (the game does not use it). 0x76d9a0 / 0x75e0f0 occur only in these two tables.
- **Deviation D1 (slot 4 kept)**: the TU sets slot 4 = 0. The port keeps the retail slot 4 (it writes only the gameTracker
  +0x1260 / +0x1270 blackboard and calls the targeter / FaceTarget, no channel write). Reason: the TU also rewrote state 231
  (record {0xe7, 0x82464160, 0x82464160, ...} against retail {0xe7, 0x8245fad8, ...} = PC 0x75f550), whose PC / retail slot 0
  reads exactly that blackboard (`0x75f550` -> `0x75f470(g+0x1270, g+0x1260, M)`), and other PC sites read +0x1260 / +0x1270
  (0x717d59..0x717e78, 0x738da5, 0x76ca71, 0x76eaf4). With slot 4 dropped, a retail consumer entered after 1008 would read stale values. TU state 231 is not ported (open,
  see 8). With bit 6 clear the stage gives exactly retail behaviour (enter / tick return, exit = retail clear).
- **Slot 2 empty**: `ret` like the TU `blr`; on the PC a 0 slot would have the same effect (skipped by 0x785a0a), kept literal.
- **Switch**: fin mask byte 0x1242020 0x3f -> 0x7f, bit 6 = this stage (bits 0-5 unchanged: fin F1-F5, chunk). Clearing bit 6
  at run time (memory write) turns the stage off for an A / B test.
- **Not ported**: the two debug prints (blr); the TU's NULL-reading print arguments.

## 7. Sites (VA, old, new)

| VA (file offset) | Old | New | What |
|---|---|---|---|
| 0x1239c70 (0x623c70), 16 B | `00000000 00000000 00000000 00000000` | `712d2401 00000000 702d2401 cb2d2401` | record 1008 slots 0..3 = enter, 0, empty, tick |
| 0x1239d04 (0x623d04), 4 B | `f0e07500` | `092f2401` | record 1015 slot 2 = exit |
| 0x1242020 (0x62c020), 1 B | `3f` | `7f` | fin mask bit 6 |
| 0x1242d70 (0x62cd70), 518 B | zeros | code (`CODE_HEX` in the patch script, source `fin1008_asm.py`) | empty / enter / tick / steer / exit |

No other byte differs (offline, byte compare of the whole file 37 -> 38).

## 8. Checks, harness sanity, what is proven and what is not

- `check_fin1008.py 38_fin1008.exe`: all MATCH . On the input stage 37: 7 DIFF (records, mask, code,
  references), building blocks MATCH. On a copy with the FaceTarget call target moved by 1 byte: 1 DIFF (external targets).
- `emu_fin1008.py 38_fin1008.exe`: 18 / 18 PASS . Real PC code runs for 0x438d00 / 0x438dc0 / 0x43e480,
  0x75e0f0 -> 0x6e66d0 -> 0x5b39f0; stubs check the targeter (ecx = CM, slot 7), FaceTarget (out 16-aligned, t), n (machine,
  n zeroed), death switch (t, &v 16-aligned, 0, 0, 0, 0, 1, v = player - target with z = 0). Every movaps in the inserted code and
  the channel writers is checked for alignment, every non-stack write against the expected range, esp / ebx / esi / edi / ebp
  after return. Harness sanity (mutated copies of the output): `cmp [x+0x40], 2 -> 3` 15 / 18, `push 7 -> 6` 13 / 18, `sub esp, 0x30 -> 0x38`
  (misaligned buffers) 13 / 18, death flag `1 -> 0` 17 / 18, input stage 37 0 / 18. An earlier run failed 7 scenarios because
  unicorn reports a 16-byte store as two 8-byte writes (harness fix, no code change).
- The contributor's `state1008_check.py` (PR #61) on the output: all required sites match, ported records
  reported as INFO with the new words.
- **Offline-proven**: the TU semantics above; the PC equivalents and argument mappings of section 3; the offsets of section 4;
  the PC slot calling convention; that the inserted code performs the TU steering / exit with these PC functions on fake memory
  (emulation, stubs for the non-leaf callees).
- **Not proven / hypothesis**: that the PC anim system consumes channel modes 2 / 3 during state 1008 the way the Xbox does (the
  PC helpers exist and are used by other states, e.g. 0x75f470; the consumer was not traced); that enter runs at a moment when
  the channel of state 1008 is already the one of the leap animation (the tick re-aims every frame anyway); the real FaceTarget
  and n functions were not emulated (stubbed); in-game effect of keeping slot 4 (D1); behaviour of retail state 231 after
  the finisher. The 1015 exit kill was never reached in the contributor's 5 runs (the strike killed first), so its effect
  in game is unknown.
- **Open**: TU state 231 (0x82464160; its code at 0x824641a0 uses a gameTracker handle at +0x1284 and the same busy test) is not ported; a later
  lever could port it and then drop slot 4 of 1008 as the TU does. The TU NULL read in the enter debug print is not ported.

Risks: a crash would most likely come from a wrong pointer chain on a machine that is not the player's (state 1008 / 1015 are in
the player's table; the code reads `[M+4]`, `[M+8]+0x280`, `[ch+0x80]` like PC 0x75f3e0 does); a stale kept handle from an earlier
finisher can steer to another living thrall if the targeter returns no handle (TU behaviour, ported as is).

## 9. What the human should test in game (Steam, a build with stage 39)

1. DLC 2, finisher Y on a downed thrall (`viking_thrall_dlc2_`, `yeti_thrall_dlc2_`, armored yeti if reachable): the leap ends
   on the thrall (no overshoot, no falling off an edge), the strike kills and the thrall chunks. Several tries, also with the
   thrall at an angle / some distance, and near a ledge.
2. DLC 1 (knight thralls) and the base game / tutorial vikings: the same finisher (the TU code has no doppelganger test, so the
   change applies everywhere, as on the Xbox TU).
3. Exit kill: a finisher where the strike does not kill (if it can be provoked, e.g. interrupted): the thrall should die and
   chunk when the move ends ("ThrallFatalityEnd" path). Report if it was never reached.
4. No crash entering / leaving the finisher; normal attacks, other moves that use facing (state 231 and the like) unchanged.
5. A / B (optional): write 0x3f to 0x1242020 at run time (bit 6 off) -> retail behaviour (overshoot expected again), 0x7f -> on.
Report per try: level, enemy, landed / overshoot, killed by strike / by exit / not, crash yes / no.
