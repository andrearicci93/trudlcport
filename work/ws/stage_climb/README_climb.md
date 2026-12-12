# Stage 46 `climb` - three published climbing fixes of the title update

Exe chain stage 46 on stage 45 `melee` (input `9b92cf01635594c5a9c91c39fd57b61b`, output
`ff579bbe84db3413b6e8e6a8b2b8bb48`). Checked offline (static and unicorn gates); **not tested in game yet**. Number and
input md5 to be agreed: they follow the final merge order (no address depends on stage 45; renumbering = a new
`IN_MD5`, a new row in `chain.py` and a new run).

The title update's published fix list names "Lara getting stuck on ledge corners", "improved jump targeting for pillar
jumps" and "ledge detection". The three blocks below are where the TU code of the matching functions differs from
retail (that these blocks are exactly the listed fixes is inferred). None of them tests for a DLC: they act in the base
game and in both DLCs. Retail and PC 1.1 have none of them.

## What the title update does

| Part | PC = retail | TU |
|---|---|---|
| ledge corner | ledge function 0x74e5a0 (retail 0x8242bc30); player tracker `[0xfadb58]` +0xc94 / +0xc98 box / t, +0xeac / +0xeb0 partner box / t; the look-ahead direction 0x787ef0 is called at 0x74eaed (it has side effects: it stores the node in [arg+0x520] and counts the access) | 0x8242ecd8, block 0x8242eeac..0x8242ef40 after the partner tests: dir = look-ahead (once, reused at 0x8242f094); partner box == box and floorf(partner t) == floorf(t) -> t = floorf(t) - 0.001 when dir == 4, else floorf(t) + 1.01 |
| jump targets on vertical segments | ParabolaVsSegment 0x6f9940 (retail 0x823f43d8), general case 0x6fa83f (vertical segment, jump with horizontal speed): t = -(v . p) / k, then max(t, 0), min(t, tMax), 1 target at the segment point | 0x823f6b08 +0x96c: t = \|t\|, fsel min tMax, fsel max 0, the segment point closest to parabola(t), then ParabolaVsPoint(tOut, ptOut, parabola, point, 1) (PC 0x6f96c0): 0..2 targets |
| edge probe, stick part | PhysicsCheckEdgesAndWalls 0x5d7fa0 (retail 0x82298780): with tuning +0x628 bit 0x4000 the fan starts at i = -1 and the stick direction is merged into the fan, also with the stick at rest | 0x82294f90 +0x4cc..+0x4dc: i = -1 only when the stick magnitude `[[0xfadfb0]+0xb0]+0x18` > 0.1; +0x5a4..+0x5f8: i = -1 probes the stick direction itself, skipped when ((first - step - stick) / 2pi - floor) x 2pi < 0.1; every i >= 0 probes first + i x step |
| edge probe, best edge | best score starts at 0.0 (0x5d80dc); a candidate wins only when score > best (0x5d975c `test ah, 5 / jp`) | +0xc0: best starts at -1.0; +0x14bc `blt`: a candidate wins unless score < best (the later of equal edges) |

## The stage

- New section `.tuclb` (VA 0x1244000, 0x1000, RWX, raw 0x62e000 = end of file), section 12: climbing is not combat, so
  it gets its own mask and marker; the `.tucmb` mask bits stay for combat. Consequence: `.tucmb` can no longer grow
  past its 0x1000 (1504 B free code left).
- Mask dword 0x1244000, default **0x0f**, marker `CLB1` at +4; layout in `work/ws/exe_chain/CATENA.md`. A clear bit =
  the PC code of that part.
- Code 0x1244100 (1007 B), assembled with clang (`asmx.py`); the translation is the fork's run-time plugin (rock-vein
  plugin 0.11 / 0.12 / 0.13) instruction by instruction, without its logging.
- Diagnostics counters (wrap, nothing in the exe reads them) so a live test can tell that the exe part ran: +0x14
  ledge nudges, +0x18 jump-target TU cases, +0x1c stick probes (0x1244014 / 0x1244018 / 0x124401c).

| bit | part | site | entry |
|---|---|---|---|
| 0 (0x01) | ledge corner | 0x74e814 (8 B `movss xmm1, [0x841134]`) -> jmp + 3 x int3: look-ahead once, the nudge, all registers and xmm kept, the moved instruction, back to 0x74e81c; the call 0x74eaed -> `clb_look`: the stored result once, else the PC lookup | 0x1244100 / 0x1244215 |
| 1 (0x02) | jump targets | 0x6fa855 (16 B fchs / fdiv / add esp, 8 / fstp [esp+0x18]) -> jmp + 11 x int3: the moved instructions, bit clear -> 0x6fa865; bit set -> the TU tail, exit 0x6fa488 with the target count | 0x1244230 |
| 2 (0x04) | edge probe stick part | 0x5d84ad (5 B `mov eax, [0xfad764]`) -> `clb_setup` (pass mode [S+0x64] = 2, start index); 0x5d8596 (5 B `cmp byte [esp+0x64], 0`) -> `clb_loop` (follows the pass mode) | 0x124430d / 0x1244389 |
| 3 (0x08) | edge probe best edge | `clb_setup` writes [S+0x13c] = -1.0 and latches the bit for the call; 0x5d975c (9 B `test ah, 5 / jp`) -> `clb_best` | 0x124430d / 0x12444ca |

- The flags are dead after 0x74e81c (`sub esp, 8` at 0x74e855 sets them before any reader), after 0x6fa865, 0x5d84b2,
  0x5d84cc, 0x5d8660, 0x5d983b, 0x5d9765 and 0x5d9839 (each sets them first or does not read them).

## Gates

| gate | result |
|---|---|
| `patch_climb.py 45 46` twice | `ff579bbe84db3413b6e8e6a8b2b8bb48` both times; section md5 `b136ac37e8e3a93b73a2a4ec735f6a04`; run on its own output: refused (input md5) |
| `check_climb.py 45 46 46.json` (capstone) | 25 / 25: 12 sections, `.tuclb` last, header fields grown; changed bytes of the old file only at the header and the six sites; `.tufin` / `.tuext` / `.tucmb` byte-equal; mask / marker / constants; code without a gap; branches only to declared PC addresses; absolute operands only declared cells / globals; sites = jmp / call + int3; main entries start with their bit test; no branch of the three PC functions into a site; flags dead after 0x74e81c |
| `emu_climb.py 45 46` (unicorn) | 165 / 165: ledge corner (7 tracker cases x full / bit cleared / only this bit: t = TU model, nudge counter +1 only on a nudge, look-ahead once with the argument, the call 0x74eaed takes the stored result once, registers / xmm kept; bit clear = stage 45); jump targets (6 values of t incl. negative, -0, NaN: bit clear = stage 45 at 0x6fa865, bit set = TU t, position bit-exact, closest-point and ParabolaVsPoint arguments, exit 0x6fa488 with the count, counter +1 only with the bit); edge setup (tuning bit on / off x 7 stick magnitudes incl. 0.1, NaN, no input object x 4 masks); loop (modes 0 / 1 = stage 45, mode 2 i >= 0 = fan angle, i = -1 probe / skip by the 0.1 gate, counter +1 only on a probe); best edge (4 FPU states x 3 other bit patterns, latch 0 = stage 45, latch 1 = TU) |
| `check_k2fix.py 46` (NEW only), `emu_melee.py 44 46`, `emu_death.py 43 46`, `emu_combat2.py 40 46`, `emu_state1004.py 39 46`, `emu_difmedium.py 41 46` | 10 / 10, 71 / 71, 195 / 195, 48 / 48, 34 / 34, 34 / 34 |
| `emu_fin1008.py 46`, `check_fin1008.py 46` | 18 / 18, all MATCH |
| `exe_patches.py check 46` | profile `b304`, no unknown entry; 45 = `b302`, 44 = `b301` |
| `exe_patches.py diff 45 46` | 11 ranges, all catalogued (`ours.climb`) |

## Test in game (not run)

| # | where | step | expected (TU) |
|---|---|---|---|
| 1 | any ledge that turns a corner (base game or DLC) | shimmy along a ledge round an outer corner where two ledge pieces meet | Lara passes the corner; she does not stop at the seam |
| 2 | a pole or pillar jump | jump from a ledge or a pole at a pole / pillar in front of Lara | the jump is aimed at the closest approach to the pole (PC 1.1 clamps a negative first estimate to the start of the jump; the fork's run-time plugin logged such cases) |
| 3 | any ledge with the stick at rest | stand at a ledge without touching the stick, then push it towards an edge | with the stick at rest no edge is searched in the stick direction; pushed, the edge in that direction is found |
| 4 | mask 0x1244000 = 0x00, repeat 1 - 3 | | PC 1.1 behaviour |
