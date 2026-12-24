## B328_animcap - Dec 2026 (exe only; number provisional; offline)

| Build | Change | Status |
|---|---|---|
| B328 exe | B323 exe (stage 53 `heap512`, after #179) + exe chain stage 54 `animcap` (`work/ws/stage_animcap/patch_animcap.py`, catalogue entry `ours.animcap`): room for 6000 loaded animations instead of 3000. Against the crash when a DLC 2 save is loaded while DLC 1 is played: Lara and the doppelganger are loaded at once, about 3900 animations. The table moves to its own section `.tuanm`; 26 operands change, no code is added. md5 `6d3a3a2a4997ba9f9a5d59c005d6ca5e` | offline: `check_animcap.py` 31 / 31, `emu_animcap.py` 61 / 61, gates of the stages 39 / 43 / 49 / 52 / 53 on the new exe; not played |
