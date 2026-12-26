# Stage 61 `nodiag`: the diagnostic loggers are no longer called (B357, number provisional)

Input stage 60 `startguard` `9d12a21d`, output `318e5595aa0bcb578ffb219e033621ca`. 19 bytes change at four sites. This exe was
played on 2026-12-26 (Proton): main menu, DLC 2, DLC 1 and the main game, the counters of the loggers stay 0. Its bytes also ran
in the exe `074981bd` with one more proposed stage (`notify`): 64 rooms loaded without a crash, the counters stay 0. A wall
run and a whole fight were not played.

## What the loggers do

They come from the work on the DLC 2 wall run (B234). Each writes into a small ring in `.tuext`. None writes a file, and no
tool of this repository reads the rings.

| Stage | Site | Runs | Writes | Instructions per call |
|---|---|---|---|---|
| 20 `log` | `0x441fb0` animation start | at every start of an animation on a channel | 64 B into 1 of 64 entries, only for numbers above 2 | 64 (18 for the numbers 0 to 2) |
| 20 `log` | `0x785967` condition of a transition | at every condition the state charts check | 32 B into 1 of 16 entries, only when the answer changed | 29 (51 when it changed) |
| 22 `logf` | `0x7594c0`, `0x7595a7` wall test | at every wall test (two conditions ask it) | 32 B into 1 of 4 entries, only when the result changed | 52 (74 when it changed) |

The instructions are counted in the emulator, the wall test with one entry in the list that `0x6f1950` searches. How often the
functions run per picture is not known. Four dumps of the running game (129 to 279 seconds after its start)
give the entries only: 54 to 84 animation starts, 1 171 to 3 328 changed conditions, no wall test.

**A fault in the animation logger.** It reads `[ebp+4]` to `[ebp+0x20]`, the frame of the caller `0x4428a0`. Another caller,
`0x444f30` (the same animation on every channel), has the last argument in ebp. The retail code allows 0 there. With 0 and a
number above 2 the logger reads address 8 and the game crashes at `0x1240e54`. Emulated, no dump of it is known.

## Change

| Address | Stage 60 | Stage 61 |
|---|---|---|
| `0x441fb0` (6 bytes) | `jmp 0x1240e00; nop` | `push ebp; mov ebp, esp; and esp, -0x10` (retail) |
| `0x785967` (7 bytes) | `jmp 0x123f860; 2 nop` | `jmp 0x123db03; 2 nop` (stage 9 `s1`) |
| `0x7594c0` (6 bytes) | `jmp 0x123f908; nop` | `push ebp; mov ebp, esp; and esp, -0x10` (retail) |
| `0x7595a7` (5 bytes) | `jmp 0x1240f68` | `cmp eax, 3; je 0x7595b5` (retail) |

- The four sites are byte-equal to stage 19 `s8n`, the exe before the loggers.
- `0x785967` must not get the retail bytes. Stage 9 put a test there for conditions without a handler, and the logger took that
  test over. With the retail call such a condition jumps to address 0.
- The code and the rings of the loggers stay in the file. Nothing reaches them, `check_nodiag.py` proves it.
- To get the loggers back, use the exe of stage 60, or write the four sites back in memory.
- No mask bit.
- `tools/win_diag` looked at `0x441fb0` to see whether the port's exe runs. It looks at `0x785dc6` now, the
  guard of stage 16 `s8`.
- The catalogue profile `b357` has fewer entries than `b356`. The tools therefore sort the profiles by their newest entry
  (`exe_patches.chain_key`), not by the number of entries.

## Gates

- `check_nodiag.py IN60.exe NEW.exe NEW.json`: 33 / 33.
- `emu_nodiag.py IN60.exe NEW.exe`: 32 / 32. 120 lists of conditions, eight cases of the wall test and the animation start from two
  callers: same result, registers, calls and writes as stage 60. Controls: the retail bytes at `0x785967` crash at address 0,
  stage 60 crashes at `0x1240e54`.
- The gates of the earlier stages as before (`run_gates.py`, names ending in `61`).

## Not covered

- The emulator replaces the condition handlers and the ray and shape tests of the wall test by fixed answers.
- No frame rate was measured.
