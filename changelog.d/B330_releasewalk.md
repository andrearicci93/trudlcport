## B330_releasewalk - Dec 2026 (exe only; number provisional)

| Build | Change | Status |
|---|---|---|
| B330 exe | B328 exe (stage 54 `animcap`, after #187) + exe chain stage 55 `releasewalk` (`work/ws/stage_releasewalk/patch_releasewalk.py`, catalogue entry `ours.releasewalk`): the render device deletes its released resources by index. Against the crash at `0x47abb7` while the area loads again after a death in the DLC 1 water area: the list of released resources grew while it was being deleted, and the loop went on in the freed buffer. 45 bytes in place, no section, no mask bit. Own protection, the Xbox game has another list there without the fault. md5 `d65cfb6295763611d09e2ce53b6b0797` | offline: `check_releasewalk.py` 21 / 21, `emu_releasewalk.py` 1008 / 1008, gates of the stages 39 / 43 .. 46 / 48 / 49 / 52 .. 54 on the new exe; the same 45 bytes played on another exe (fork build `4acbeb10`, 2026-12-23), this exe not played |
