# Stage 51 `threadcap`: start-up on PCs with more than 31 logical CPUs (number provisional)

`patch_threadcap.py IN.exe OUT.exe` on stage 50 `continue` (md5 `31e73fc7ce89edb1233c24658ef6aa69`), output md5
`6751d4f8532d387b5da06d10d5912eea` (`.tucmb` md5 `f35e317a13dd780e0e66bf7ff47f362a`), 138 bytes changed: one `.text`
site, the `.tucmb` mask dword and the code. Gates: `check_threadcap.py IN50.exe NEW.exe NEW.json` (capstone) and
`emu_threadcap.py IN50.exe NEW.exe` (unicorn); both take `--out FILE`.

## What goes wrong (PC 1.1 and every chain stage up to 50)

| Step | PC | Address |
|---|---|---|
| Call | WinMain calls the CPU topology count once, before anything else is loaded | `0x479c80` -> `0x47a0bb` -> `0x4a28e0` -> `0x4a2904` -> `0x4a21d0` |
| Masks | `GetProcessAffinityMask(GetCurrentProcess(), &process, &system)` (the only use of that import) | `0x4a2238` `call [0x83e0a8]` |
| Unequal masks | returns 8 at once (why `start /affinity FFFF tru.exe` helps) | `0x4a2244` |
| Loop | `mask = 1 << i` while `mask <= system` (unsigned): `SetThreadAffinityMask(GetCurrentThread(), mask)`, cpuid, one byte per CPU into two 256-byte stack arrays | `0x4a2270`, `0x4a235d` / `0x4a23e8` |
| Step | `mov eax, 1; mov ecx, edi; shl eax, cl` - x86 shifts modulo 32, so after bit 31 the mask is 1 again; the loop leaves only when the mask exceeds the system mask or becomes 0 | `0x4a2455` |
| Fault | with bit 31 set in the system mask (a 32-bit process on a PC with 32 or more logical CPUs sees `0xffffffff`) neither happens: the loop does not end and `0x4a235d` writes past its stack array (start-up crash `0xc0000409`) | `0x4a235d` |
| After | the count restores the process mask (`0x4a2477`), WinMain then pins the main thread to CPU 0 (`0x47a0c9`); the worker pool takes CPU count - 1 workers (`0x4a28e0`) | `0x4a246c`, `0x47a0c9` |

## Fix

| Bit (`.tucmb` mask `0x1243000`, byte `0x1243002`) | Rule |
|---|---|
| 23 (`0x80`) | after the real `GetProcessAffinityMask` succeeded: a mask with a bit at or above bit 31 (LIMIT) keeps only its lowest 8 (CAP) set bits of bits 0..30; a mask with at most 31 CPUs stays as it is |

Site `0x4a2238` (`call [0x83e0a8]`, 6 B) -> `call 0x1243cf0; nop`. The cave pushes the same three arguments again, calls
`GetProcessAffinityMask` through the same import slot `0x83e0a8` and returns with `ret 0xc` to the `nop` at `0x4a223d`,
eax = the API's result. A failed call, bit 23 clear, or no mask with bit 31: both masks and eax exactly as the API left
them = stage 50. Each mask is capped on its own, so `start /affinity FFFF` on such a PC (process `0xffff`, system
`0xffffffff` -> `0xff`) still takes the game's unequal-mask path (8 at once), and a PC that reports 32 or more CPUs
(`0xffffffff` / `0xffffffff` -> `0xff` / `0xff`) runs the loop for 8 CPUs and returns as on an 8-CPU PC.

Why LIMIT 31: bit 31 is exactly the case the loop cannot end; up to 31 CPUs (`0x7fffffff`) the step `0x80000000`
exceeds the mask and the loop ends. Why CAP 8: the same answer the unequal-mask path gives; with the same cap as a
run-time plugin on a PC with 36 logical CPUs, 8 / 16 / 24 CPUs start and load, 25 and more hang at the first load (the
worker pool), and more workers loaded no faster.

Diagnostics (run time only, 0 in the file): `0x1243104` count of capped calls (wraps), `0x1243108` process mask and
`0x124310c` system mask before the last cap. Code `0x1243cf0` .. `0x1243d83` (148 B: affinity call `0x1243cf0`, mask cap
`0x1243d55`), free code behind it up to `0x1244000` (636 B).

## Gates (offline)

- `check_threadcap.py`: the site decodes to `call 0x1243cf0; nop`; the rest of the CPU count `0x4a21d0 .. 0x4a25da` and
  WinMain's call byte-equal; the cave decodes to the expected list; mask `0xfffffc`; cells 0 in the file; every changed
  byte in a declared range; the stage 38 .. 50 code, the `.tucmb` tables / cells and every other section byte-equal.
- `emu_threadcap.py`: part A runs `0x4a2215 .. 0x4a223e` (arguments, GetCurrentProcess, the affinity call), part B the
  whole count `0x4a21d0` with stubbed Windows calls, 17 mask cases (1 / 8 / 16 / 24 / 31 / 32 CPUs, 36 and 64 CPUs as a
  32-bit process sees them, `/affinity` cases, non-contiguous masks, a failed call) x 8 `.tucmb` masks. Stage 50 overruns
  (more than 40 `SetThreadAffinityMask` calls) exactly when both masks are equal and have bit 31; stage 51 then returns
  after the calls `1, 2, 4 .. 0x80` and the restore `0xff`, and in every case behaves as stage 50 given the capped masks.

## Plugins

A plugin that patches the same call checks its bytes first: the fork's TruQoL 0.1.0 / 0.1.8 `[Startup] ThreadCap`
compares `ff15a8e08300 8b557c 3b5578 7407 b008` at `0x4a2238`; on stage 51 the first six bytes differ, so it logs
"does not match this tru.exe" and patches nothing. The stage then does the cap. On older exes the plugin still works.
