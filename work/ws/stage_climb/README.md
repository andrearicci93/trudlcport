# Exe stages for Lara's climbing

Stages of the exe chain (`work/ws/exe_chain`) that bring title-update behaviour of Lara's climbing into the PC exe.
Each script asserts its input md5 and writes a manifest `OUT.json` next to the output. The rock-vein drop K2 is stage
43 `k2fix` (`work/ws/stage_k2fix`).

| Files | Stage |
|---|---|
| `patch_climb.py`, `check_climb.py`, `emu_climb.py` | stage 46 `climb` on stage 45 `melee` (own section `.tuclb`, mask 0x1244000): the TU's three published climbing fixes - ledge corner, jump targets on vertical segments, edge probe - for the whole game, `README_climb.md` |

Requirements: `capstone`, `unicorn` (`requirements.txt`). Commands (repository root):
`python -I -B work/ws/stage_climb/patch_climb.py IN45.exe OUT.exe`, `python -I -B work/ws/stage_climb/check_climb.py IN45.exe OUT.exe [OUT.json]`,
`python -I -B work/ws/stage_climb/emu_climb.py IN45.exe OUT.exe` (`patch_climb.py` needs clang in PATH).
