# Exe stages for Lara's climbing and the rock veins

Stages of the exe chain (`work/ws/exe_chain`) that bring title-update behaviour of Lara's climbing into the PC exe.
Each script asserts its input md5 and writes a manifest `OUT.json` next to the output.

| Files | Stage |
|---|---|
| `patch_k2.py`, `check_k2.py`, `emu_k2.py` | stage 45 `k2` on stage 44 `melee`: the rock-vein drop K2 of stage 7 set to the TU value 474.075 (4 bytes in `.tuext`), `README_k2.md` |

Requirements: `capstone`, `unicorn` (`requirements.txt`). Commands (repository root):
`python -I -B work/ws/stage_climb/patch_k2.py IN44.exe OUT.exe`, `python -I -B work/ws/stage_climb/check_k2.py IN44.exe OUT.exe`,
`python -I -B work/ws/stage_climb/emu_k2.py IN44.exe OUT.exe`.
